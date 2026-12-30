"""Attendance computation shared by the dashboard, the reports and the summary emails.

Every day of every employee gets one status:

- ``present``: at least one attendance started that day (local time of the employee);
- ``holiday``: a public holiday of the company or of the employee's working schedule;
- ``leave``: an approved time off covers the scheduled hours;
- ``absent``: a scheduled working day without attendance, holiday or full-day time off;
- ``upcoming``: today, the scheduled start plus the grace period is not reached yet;
- ``future``: a scheduled working day after today;
- ``off``: no working hours scheduled (weekend or day off).

Late check-ins and early departures are measured against the scheduled hours of that day and the grace periods of
the company. Employees without a working schedule use the default working days and hours of the company.
"""
import inspect
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from odoo import api, fields, models, _

UTC = dt_timezone.utc
EXPECTED = ('present', 'absent')


def zone(name):
    try:
        return ZoneInfo(name or 'UTC')
    except Exception:
        return ZoneInfo('UTC')


def naive_utc(value):
    return value.astimezone(UTC).replace(tzinfo=None)


def aware(value):
    """Odoo datetimes are naive UTC."""
    return value.replace(tzinfo=UTC)


def hm(value):
    return value.strftime('%H:%M') if value else False


def overlap_hours(a_start, a_end, b_start, b_end):
    seconds = (min(a_end, b_end) - max(a_start, b_start)).total_seconds()
    return max(seconds, 0) / 3600


def leave_type(leave):
    """The time off type: ``holiday_status_id`` up to Odoo 19, a work entry type on Odoo 20."""
    if 'holiday_status_id' in leave._fields:
        return leave.holiday_status_id
    return leave.work_entry_type_id


def has_access(records, operation):
    if hasattr(records, 'has_access'):
        return records.has_access(operation)
    return records.check_access_rights(operation, raise_exception=False)


class AttendanceEngine(models.AbstractModel):
    _name = 'axa.attendance.engine'
    _description = 'Attendance Dashboard Engine'

    # ------------------------------------------------------------------ scope

    @api.model
    def _is_manager(self):
        user = self.env.user
        return user.has_group('hr_attendance.group_hr_attendance_manager') or user.has_group('hr.group_hr_manager')

    @api.model
    def _allowed_employees(self):
        """Employees the current user may see: everyone for attendance and HR administrators, otherwise the
        employee's own department and sub-departments, the departments they manage and, where Odoo has them, the
        employees whose attendances they approve. Returned with superuser rights; never return them unscoped."""
        Employee = self.env['hr.employee'].sudo()
        base = [('company_id', 'in', self.env.companies.ids)]
        if self._is_manager():
            return Employee.search(base)
        user = self.env.user
        own = Employee.search([('user_id', '=', user.id)])
        departments = own.department_id | self.env['hr.department'].sudo().search([('manager_id', 'in', own.ids)])
        alternatives = [[('id', 'in', own.ids)]]
        if departments:
            alternatives.append([('department_id', 'child_of', departments.ids)])
        if 'attendance_manager_id' in Employee._fields:
            alternatives.append([('attendance_manager_id', '=', user.id)])
        domain = list(base) + ['|'] * (len(alternatives) - 1)
        for alternative in alternatives:
            domain += alternative
        return Employee.search(domain)

    @api.model
    def _scope(self, filters=None):
        filters = filters or {}
        employees = self._allowed_employees()
        if filters.get('company_id'):
            employees = employees.filtered(lambda e: e.company_id.id == int(filters['company_id']))
        if filters.get('department_id'):
            departments = self.env['hr.department'].sudo().search(
                [('id', 'child_of', int(filters['department_id']))])
            employees = employees.filtered(lambda e: e.department_id in departments)
        if filters.get('employee_id'):
            employees = employees.filtered(lambda e: e.id == int(filters['employee_id']))
        return employees

    @api.model
    def _check_employees(self, employee_ids):
        """The allowed subset of ``employee_ids``; used before acting on records chosen in the browser."""
        allowed = self._allowed_employees()
        return allowed.filtered(lambda e: e.id in set(employee_ids))

    # ------------------------------------------------------------------ periods

    @api.model
    def _today(self):
        return fields.Date.context_today(self)

    @api.model
    def _period(self, filters=None):
        filters = filters or {}
        today = self._today()
        year = int(filters.get('year') or today.year)
        month = int(filters.get('month') or today.month)
        start = date(year, month, 1)
        end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return start, end

    @api.model
    def _tz(self, employee):
        """The time zone Odoo uses for the employee's working schedule: the employee's own time zone on Odoo 20
        (by version), the time zone of the employee's resource before."""
        calendars = self.env['resource.calendar']
        if 'resources_per_tz' in inspect.signature(type(calendars)._attendance_intervals_batch).parameters:
            return zone(employee._get_tz())
        calendar = employee.resource_calendar_id
        return zone(employee.resource_id.tz or employee.tz or ('tz' in calendar._fields and calendar.tz)
                    or self.env.user.tz)

    # ------------------------------------------------------------------ schedules

    @api.model
    def _calendar_intervals(self, calendar, start, end, employees):
        """Theoretical working intervals of the calendar for these employees, without time off, as
        ``{resource_id: [(start, stop, attendance), ...]}`` (timezone-aware datetimes)."""
        params = inspect.signature(type(calendar)._attendance_intervals_batch).parameters
        if 'resources_per_tz' in params:
            per_tz = employees._get_resources_per_tz()
            return calendar._attendance_intervals_batch(start, end, resources_per_tz=per_tz)
        return calendar._attendance_intervals_batch(start, end, resources=employees.resource_id)

    @api.model
    def _schedules(self, employees, date_from, date_to):
        """``{employee_id: {date: [(start, end)]}}`` in the employee's local time, the employees whose schedule
        is flexible (hours expected, no start or end), and the ``(employee_id, date)`` pairs whose hours are set
        without times (duration-based attendances, Odoo 19 and later)."""
        result = defaultdict(lambda: defaultdict(list))
        flexible = set()
        loose = set()
        start = datetime.combine(date_from - timedelta(days=1), time.min, UTC)
        end = datetime.combine(date_to + timedelta(days=2), time.min, UTC)
        groups = defaultdict(lambda: self.env['hr.employee'].sudo())
        for employee in employees:
            groups[employee.resource_calendar_id] |= employee
        for calendar, group in groups.items():
            is_flexible = calendar and (calendar._is_flexible() if hasattr(calendar, '_is_flexible')
                                        else getattr(calendar, 'flexible_hours', False))
            if is_flexible:
                hours = calendar.hours_per_day or 8.0
                for employee in group:
                    flexible.add(employee.id)
                    self._default_schedule(result[employee.id], employee, date_from, date_to, hours=hours)
                continue
            if not calendar:
                for employee in group:
                    self._default_schedule(result[employee.id], employee, date_from, date_to)
                continue
            intervals = self._calendar_intervals(calendar.sudo(), start, end, group)
            for employee in group:
                tz = self._tz(employee)
                for item in intervals.get(employee.resource_id.id, []):
                    begin, stop = item[0].astimezone(tz), item[1].astimezone(tz)
                    if stop - begin > timedelta(hours=24):
                        continue
                    day = begin.date()
                    if date_from <= day <= date_to and stop > begin:
                        result[employee.id][day].append((begin, stop))
                        payload = item[2] if len(item) > 2 else None
                        if payload is not None and getattr(payload[:1], 'duration_based', False):
                            # hours without set times (Odoo 19+): placed by Odoo around noon, no fixed start
                            loose.add((employee.id, day))
        return result, flexible, loose

    @api.model
    def _default_schedule(self, days, employee, date_from, date_to, hours=None):
        company = employee.company_id
        tz = self._tz(employee)
        weekdays = company._axa_default_weekdays()
        hours = hours or company.axa_default_hours
        day = date_from
        while day <= date_to:
            if day.weekday() in weekdays:
                begin = datetime.combine(day, time.min, tz) + timedelta(hours=company.axa_default_start)
                days[day].append((begin, begin + timedelta(hours=hours)))
            day += timedelta(days=1)

    # ------------------------------------------------------------------ data

    @api.model
    def _holidays(self, employees, date_from, date_to):
        """Public holidays (time off without employee) of the companies and of the employees' schedules."""
        start = datetime.combine(date_from - timedelta(days=1), time.min)
        end = datetime.combine(date_to + timedelta(days=2), time.min)
        calendars = employees.resource_calendar_id
        return self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('date_from', '<', end), ('date_to', '>', start),
            '|', ('calendar_id', '=', False), ('calendar_id', 'in', calendars.ids),
            '|', ('company_id', '=', False), ('company_id', 'in', employees.company_id.ids),
        ], order='date_from')

    @api.model
    def _time_off(self, employees, date_from, date_to, states=('validate',)):
        start = datetime.combine(date_from - timedelta(days=1), time.min)
        end = datetime.combine(date_to + timedelta(days=2), time.min)
        return self.env['hr.leave'].sudo().search([
            ('employee_id', 'in', employees.ids), ('state', 'in', list(states)),
            ('date_from', '<', end), ('date_to', '>', start),
        ], order='date_from')

    @api.model
    def _attendances(self, employees, date_from, date_to):
        start = datetime.combine(date_from - timedelta(days=1), time.min)
        end = datetime.combine(date_to + timedelta(days=2), time.min)
        return self.env['hr.attendance'].sudo().search([
            ('employee_id', 'in', employees.ids), ('check_in', '<', end),
            '|', ('check_out', '=', False), ('check_out', '>', start),
        ], order='check_in')

    # ------------------------------------------------------------------ days

    @api.model
    def _days(self, employees, date_from, date_to):
        """``{employee_id: {date: day}}`` for every day of the period (see the module docstring)."""
        employees = employees.sudo()
        result = {}
        if not employees:
            return result
        now = datetime.now(UTC)
        schedules, flexible, loose = self._schedules(employees, date_from, date_to)
        holidays = self._holidays(employees, date_from, date_to)
        time_off = defaultdict(list)
        for leave in self._time_off(employees, date_from, date_to):
            time_off[leave.employee_id.id].append(leave)
        attendances = defaultdict(lambda: defaultdict(list))
        for attendance in self._attendances(employees, date_from, date_to):
            employee = attendance.employee_id
            local = aware(attendance.check_in).astimezone(self._tz(employee))
            attendances[employee.id][local.date()].append(attendance)
        for employee in employees:
            tz = self._tz(employee)
            company = employee.company_id
            late_grace = timedelta(minutes=company.axa_late_grace)
            early_grace = timedelta(minutes=company.axa_early_grace)
            today = now.astimezone(tz).date()
            days = {}
            day = date_from
            while day <= date_to:
                windows = sorted(schedules[employee.id].get(day, []))
                scheduled = sum((stop - begin).total_seconds() for begin, stop in windows) / 3600
                day_start = datetime.combine(day, time.min, tz)
                day_end = day_start + timedelta(days=1)
                check = windows or [(day_start, day_end)]
                fixed = employee.id not in flexible and (employee.id, day) not in loose
                info = {
                    'date': fields.Date.to_string(day), 'weekday': day.weekday(), 'scheduled': round(scheduled, 2),
                    'start': hm(windows[0][0]) if windows and fixed else False,
                    'end': hm(windows[-1][1]) if windows and fixed else False,
                    'worked': 0.0, 'check_in': False, 'check_out': False, 'late': 0, 'early': 0, 'overtime': 0.0,
                    'leave': False, 'leave_partial': False, 'holiday': False, 'open': False, 'missing_out': False,
                    'attendances': [],
                }
                for holiday in holidays:
                    if holiday.calendar_id and holiday.calendar_id != employee.resource_calendar_id:
                        continue
                    if holiday.company_id and holiday.company_id != company:
                        continue
                    h_start, h_end = aware(holiday.date_from), aware(holiday.date_to)
                    if any(overlap_hours(b, s, h_start, h_end) > 0 for b, s in check):
                        info['holiday'] = holiday.name or _('Public Holiday')
                        break
                leave_hours = 0.0
                for leave in time_off[employee.id]:
                    l_start, l_end = aware(leave.date_from), aware(leave.date_to)
                    hours = sum(overlap_hours(b, s, l_start, l_end) for b, s in check)
                    if hours > 0:
                        leave_hours += hours
                        info['leave'] = leave_type(leave).name
                if info['leave'] and windows and leave_hours < scheduled - 0.01:
                    info['leave_partial'] = True
                records = attendances[employee.id].get(day, [])
                if records:
                    worked = 0.0
                    breaks = [(windows[i][1], windows[i + 1][0]) for i in range(len(windows) - 1)
                              if windows[i + 1][0] > windows[i][1]] if fixed else []
                    for attendance in records:
                        check_in = aware(attendance.check_in)
                        if attendance.check_out:
                            stop = aware(attendance.check_out)
                        elif day == today:
                            stop = now
                            info['open'] = True
                        else:
                            stop = check_in
                            info['missing_out'] = True
                        # the breaks of the working schedule (lunch) are not worked time
                        hours = (stop - check_in).total_seconds() / 3600 - sum(
                            overlap_hours(check_in, stop, b, e) for b, e in breaks)
                        worked += max(hours, 0)
                        info['attendances'].append({
                            'id': attendance.id,
                            'check_in': hm(check_in.astimezone(tz)),
                            'check_out': hm(aware(attendance.check_out).astimezone(tz))
                            if attendance.check_out else False,
                            'worked': round(max(hours, 0), 2),
                        })
                    first_in = aware(records[0].check_in).astimezone(tz)
                    outs = [aware(a.check_out).astimezone(tz) for a in records if a.check_out]
                    last_out = max(outs) if outs and not (info['open'] or info['missing_out']) else False
                    info.update(status='present', worked=round(worked, 2), check_in=hm(first_in),
                                check_out=hm(last_out), live_since=fields.Datetime.to_string(records[-1].check_in)
                                if info['open'] else False)
                    if windows and fixed and not info['leave']:
                        if first_in > windows[0][0] + late_grace:
                            info['late'] = int((first_in - windows[0][0]).total_seconds() // 60)
                        if last_out and last_out < windows[-1][1] - early_grace:
                            info['early'] = int((windows[-1][1] - last_out).total_seconds() // 60)
                    expected = 0.0 if info['holiday'] else max(scheduled - leave_hours, 0)
                    info['overtime'] = round(max(worked - expected, 0), 2) if not info['open'] else 0.0
                elif info['holiday'] and windows:
                    info['status'] = 'holiday'
                elif info['leave'] and windows and not info['leave_partial']:
                    info['status'] = 'leave'
                elif windows:
                    if day > today:
                        info['status'] = 'future'
                    elif day == today and (not fixed or now < windows[0][0] + late_grace):
                        info['status'] = 'upcoming'
                    else:
                        info['status'] = 'absent'
                else:
                    info['status'] = 'holiday' if info['holiday'] else 'off'
                days[day] = info
                day += timedelta(days=1)
            result[employee.id] = days
        return result

    # ------------------------------------------------------------------ summaries

    @api.model
    def _summary(self, days):
        """Totals of one employee's days."""
        total = Counter()
        hours = defaultdict(float)
        for info in days.values():
            status = info['status']
            total[status] += 1
            if info['scheduled'] and not info['holiday']:
                total['working_days'] += 1
            if info['leave']:
                total['leave_days'] += 0.5 if info['leave_partial'] else 1
            if status in EXPECTED and info['scheduled'] and not info['holiday'] and not (
                    info['leave'] and not info['leave_partial']):
                total['expected'] += 1
                if status == 'present':
                    total['present_expected'] += 1
                    hours['scheduled'] += info['scheduled']
            if info['late']:
                total['late'] += 1
                total['late_minutes'] += info['late']
            if info['early']:
                total['early'] += 1
            if info['missing_out']:
                total['missing_out'] += 1
            hours['worked'] += info['worked']
            hours['overtime'] += info['overtime']
        rate = round(100.0 * total['present_expected'] / total['expected'], 1) if total['expected'] else None
        return {
            'working_days': total['working_days'], 'expected_days': total['expected'],
            'present_expected': total['present_expected'],
            'present_days': total['present'], 'absent_days': total['absent'], 'leave_days': total['leave_days'],
            'holiday_days': total['holiday'], 'off_days': total['off'], 'late_count': total['late'],
            'late_minutes': total['late_minutes'], 'early_count': total['early'],
            'missing_out': total['missing_out'], 'worked_hours': round(hours['worked'], 2),
            'overtime_hours': round(hours['overtime'], 2), 'attendance_rate': rate,
        }

    @api.model
    def _employee_rows(self, employees, days):
        rows = []
        for employee in employees:
            row = self._summary(days.get(employee.id, {}))
            row.update(id=employee.id, name=employee.name, department=employee.department_id.name or '',
                       job=employee.job_title or '', company=employee.company_id.name)
            rows.append(row)
        return rows

    @api.model
    def _report_data(self, employees, date_from, date_to):
        """Values for the Excel and PDF reports and the summary emails."""
        employees = employees.sudo().sorted(lambda e: (e.department_id.name or '', e.name or ''))
        days = self._days(employees, date_from, date_to)
        rows = self._employee_rows(employees, days)
        details = {employee.id: [days[employee.id][d] for d in sorted(days[employee.id])] for employee in employees}
        return {'rows': rows, 'details': details, 'date_from': date_from, 'date_to': date_to}
