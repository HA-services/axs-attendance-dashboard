from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .engine import UTC, aware, has_access, hm, leave_type

STATUS_LABELS = {
    'present': 'Present', 'absent': 'Absent', 'leave': 'On Leave', 'holiday': 'Holiday', 'off': 'Day Off',
    'upcoming': 'Not Yet In', 'future': 'Scheduled',
}
WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


class AttendanceDashboard(models.AbstractModel):
    _name = 'axa.dashboard'
    _description = 'Attendance Dashboard'

    def _engine(self):
        return self.env['axa.attendance.engine']

    def _labels(self):
        return {key: _(label) for key, label in STATUS_LABELS.items()}

    # ------------------------------------------------------------------ filters

    @api.model
    def get_filters(self):
        engine = self._engine()
        employees = engine._allowed_employees()
        today = engine._today()
        company = self.env.company
        years = sorted({today.year - 2, today.year - 1, today.year, today.year + 1})
        months = [{'id': m, 'name': date(2000, m, 1).strftime('%B')} for m in range(1, 13)]
        lang = self.env['res.lang']._lang_get(self.env.user.lang or 'en_US')
        week_start = int(getattr(lang, 'week_start', '1') or 1) - 1 if lang else 0
        return {
            'companies': [{'id': c.id, 'name': c.name} for c in employees.company_id.sorted('name')],
            'departments': [{'id': d.id, 'name': d.display_name}
                            for d in employees.department_id.sorted(lambda d: d.display_name or '')],
            'employees': [{'id': e.id, 'name': e.name, 'department_id': e.department_id.id,
                           'departments': [int(x) for x in (e.department_id.parent_path or '').split('/') if x],
                           'company_id': e.company_id.id} for e in employees.sorted('name')],
            'months': months, 'years': years, 'month': today.month, 'year': today.year,
            'today': fields.Date.to_string(today), 'is_manager': engine._is_manager(),
            'all_access': engine._is_manager(), 'refresh': company.axa_refresh_seconds,
            'can_mail': has_access(self.env['axa.mail.wizard'], 'create'),
            'can_write_attendance': has_access(self.env['hr.attendance'], 'write'),
            'week_start': week_start % 7, 'weekdays': [_(d) for d in WEEKDAYS], 'labels': self._labels(),
            'self_employee': (employees.filtered(lambda e: e.user_id == self.env.user)[:1].id or False),
        }

    # ------------------------------------------------------------------ today

    @api.model
    def get_today(self, filters=None):
        engine = self._engine()
        employees = engine._scope(filters)
        today = engine._today()
        days = engine._days(employees, today - timedelta(days=1), today + timedelta(days=1))
        counts = Counter()
        rows = []
        for employee in employees.sorted('name'):
            tz = engine._tz(employee)
            local_today = datetime.now(UTC).astimezone(tz).date()
            info = days.get(employee.id, {}).get(local_today) or days.get(employee.id, {}).get(today)
            if not info:
                continue
            status = info['status']
            counts[status] += 1
            if info['late']:
                counts['late'] += 1
            if info['open']:
                counts['checked_in'] += 1
            rows.append({
                'id': employee.id, 'name': employee.name, 'department': employee.department_id.name or '',
                'job': employee.job_title or '', 'status': status, 'check_in': info['check_in'],
                'check_out': info['check_out'], 'worked': info['worked'], 'open': info['open'],
                'live_since': info.get('live_since') or False, 'late': info['late'], 'early': info['early'],
                'leave': info['leave'], 'holiday': info['holiday'], 'start': info['start'], 'end': info['end'],
                'scheduled': info['scheduled'],
            })
        missing = self.env['hr.attendance'].sudo().search([
            ('employee_id', 'in', employees.ids), ('check_out', '=', False),
            ('check_in', '<', datetime.combine(today, time.min) - timedelta(hours=14)),
        ], order='check_in desc', limit=50)
        missing = missing.filtered(lambda a: aware(a.check_in).astimezone(engine._tz(a.employee_id)).date() < today)
        recent = self.env['hr.attendance'].sudo().search([
            ('employee_id', 'in', employees.ids),
            ('check_in', '>=', datetime.combine(today, time.min) - timedelta(days=1)),
        ], order='write_date desc, id desc', limit=40)
        events = []
        for attendance in recent:
            tz = engine._tz(attendance.employee_id)
            for kind, value in (('in', attendance.check_in), ('out', attendance.check_out)):
                if value and aware(value).astimezone(tz).date() == today:
                    events.append({'id': attendance.id, 'employee': attendance.employee_id.name,
                                   'employee_id': attendance.employee_id.id, 'kind': kind,
                                   'time': hm(aware(value).astimezone(tz)), 'stamp': fields.Datetime.to_string(value)})
        events.sort(key=lambda e: e['stamp'], reverse=True)
        return {
            'kpis': {
                'total': len(rows), 'present': counts['present'], 'late': counts['late'],
                'absent': counts['absent'], 'leave': counts['leave'], 'holiday': counts['holiday'],
                'off': counts['off'], 'upcoming': counts['upcoming'], 'checked_in': counts['checked_in'],
                'missing_out': len(missing),
            },
            'rows': rows,
            'recent': events[:12],
            'missing': [{'id': a.id, 'employee': a.employee_id.name, 'employee_id': a.employee_id.id,
                         'check_in': fields.Datetime.to_string(a.check_in)} for a in missing],
            'date': fields.Date.to_string(today),
            'now': fields.Datetime.to_string(fields.Datetime.now()),
        }

    # ------------------------------------------------------------------ calendar

    @api.model
    def get_calendar(self, filters=None, employee_id=None):
        engine = self._engine()
        filters = dict(filters or {})
        employees = engine._scope(dict(filters, employee_id=False))
        employee = employees.filtered(lambda e: e.id == int(employee_id or filters.get('employee_id') or 0))
        if not employee:
            own = employees.filtered(lambda e: e.user_id == self.env.user)
            employee = (own or employees)[:1]
        date_from, date_to = engine._period(filters)
        result = {'employee': False, 'weeks': [], 'summary': {}, 'period': [fields.Date.to_string(date_from),
                                                                         fields.Date.to_string(date_to)]}
        if not employee:
            return result
        filters_week = self.get_filters()['week_start']
        first = date_from - timedelta(days=(date_from.weekday() - filters_week) % 7)
        last = date_to + timedelta(days=(filters_week - 1 - date_to.weekday()) % 7)
        days = engine._days(employee, first, last)[employee.id]
        weeks, week = [], []
        day = first
        while day <= last:
            info = dict(days[day], day=day.day, in_month=date_from <= day <= date_to)
            week.append(info)
            if len(week) == 7:
                weeks.append(week)
                week = []
            day += timedelta(days=1)
        month_days = {d: v for d, v in days.items() if date_from <= d <= date_to}
        result.update(
            employee={'id': employee.id, 'name': employee.name, 'department': employee.department_id.name or '',
                      'job': employee.job_title or '',
                      'schedule': employee.resource_calendar_id.name or _('Default working hours')},
            weeks=weeks, summary=engine._summary(month_days),
            can_edit=has_access(self.env['hr.attendance'], 'write'),
            can_create=has_access(self.env['hr.attendance'], 'create'),
            can_delete=has_access(self.env['hr.attendance'], 'unlink'),
        )
        return result

    # ------------------------------------------------------------------ overview

    @api.model
    def get_overview(self, filters=None):
        engine = self._engine()
        employees = engine._scope(filters)
        date_from, date_to = engine._period(filters)
        days = engine._days(employees, date_from, date_to)
        rows = engine._employee_rows(employees, days)
        today = engine._today()
        trend, daily, weekly = [], [], defaultdict(float)
        day = date_from
        while day <= date_to:
            present = expected = late = 0
            hours = 0.0
            for employee_days in days.values():
                info = employee_days[day]
                is_expected = info['status'] in ('present', 'absent') and info['scheduled'] and not info['holiday'] \
                    and not (info['leave'] and not info['leave_partial'])
                if is_expected:
                    expected += 1
                    present += 1 if info['status'] == 'present' else 0
                late += 1 if info['late'] else 0
                hours += info['worked']
            if day <= today and (expected or present):
                trend.append({'date': fields.Date.to_string(day), 'day': day.day, 'present': present,
                              'expected': expected, 'late': late})
            daily.append({'date': fields.Date.to_string(day), 'day': day.day, 'hours': round(hours, 1),
                          'weekday': day.weekday()})
            iso = day.isocalendar()
            weekly['%s-W%02d' % (iso[0], iso[1])] += hours
            day += timedelta(days=1)
        departments = defaultdict(lambda: Counter())
        for row in rows:
            key = row['department'] or _('No Department')
            departments[key]['expected'] += row['expected_days']
            departments[key]['present'] += row['present_expected']
            departments[key]['employees'] += 1
        dept_rows = sorted(({
            'name': name, 'employees': c['employees'],
            'rate': round(100.0 * c['present'] / c['expected'], 1) if c['expected'] else None,
        } for name, c in departments.items()), key=lambda r: (r['rate'] is None, -(r['rate'] or 0), r['name']))
        ranked = [r for r in rows if r['expected_days']]
        top = sorted(ranked, key=lambda r: (-(r['attendance_rate'] or 0), r['late_count'], -r['worked_hours']))[:5]
        expected = sum(r['expected_days'] for r in rows)
        present_expected = sum(r['present_expected'] for r in rows)
        working = Counter(engine._summary(dict(d))['working_days'] for d in days.values())
        return {
            'kpis': {
                'employees': len(rows),
                'working_days': working.most_common(1)[0][0] if working else 0,
                'attendance_rate': round(100.0 * present_expected / expected, 1) if expected else None,
                'late': sum(r['late_count'] for r in rows), 'early': sum(r['early_count'] for r in rows),
                'overtime': round(sum(r['overtime_hours'] for r in rows), 1),
                'worked': round(sum(r['worked_hours'] for r in rows), 1),
                'absent': sum(r['absent_days'] for r in rows), 'leave': sum(r['leave_days'] for r in rows),
            },
            'trend': trend, 'daily': daily,
            'weekly': [{'week': k.split('-')[1], 'hours': round(v, 1)} for k, v in sorted(weekly.items())],
            'departments': dept_rows, 'top': top,
            'rows': sorted(rows, key=lambda r: r['name']),
            'period': [fields.Date.to_string(date_from), fields.Date.to_string(date_to)],
        }

    # ------------------------------------------------------------------ leaves

    @api.model
    def get_leaves(self, filters=None):
        engine = self._engine()
        employees = engine._scope(filters)
        date_from, date_to = engine._period(filters)
        today = engine._today()
        Leave = self.env['hr.leave'].sudo()
        pending = Leave.search([('employee_id', 'in', employees.ids), ('state', 'in', ['confirm', 'validate1'])],
                               order='date_from', limit=200)
        approved = engine._time_off(employees, date_from, date_to)
        upcoming = engine._time_off(employees, today + timedelta(days=1), today + timedelta(days=14))
        on_leave = engine._time_off(employees, today, today).filtered(
            lambda l: l.date_from.date() <= today <= l.date_to.date())
        by_type = defaultdict(float)
        for leave in approved:
            start = max(leave.date_from.date(), date_from)
            end = min(leave.date_to.date(), date_to)
            span = (leave.date_to.date() - leave.date_from.date()).days + 1
            share = ((end - start).days + 1) / span if span > 0 else 1
            by_type[leave_type(leave).name] += (leave.number_of_days or 0) * share
        holidays = engine._holidays(employees, date_from, date_to).filtered(
            lambda h: h.date_from.date() <= date_to and h.date_to.date() >= date_from)
        weekend = 0
        day = date_from
        weekdays = self.env.company._axa_default_weekdays()
        while day <= date_to:
            weekend += 0 if day.weekday() in weekdays else 1
            day += timedelta(days=1)
        can_validate = self.env.user.has_group('hr_holidays.group_hr_holidays_user')

        def leave_dict(leave):
            return {
                'id': leave.id, 'employee': leave.employee_id.name, 'employee_id': leave.employee_id.id,
                'department': leave.employee_id.department_id.name or '', 'type': leave_type(leave).name,
                'date_from': fields.Date.to_string(leave.date_from.date()),
                'date_to': fields.Date.to_string(leave.date_to.date()),
                'days': round(leave.number_of_days or 0, 2), 'state': leave.state,
                'state_label': dict(leave._fields['state']._description_selection(self.env)).get(leave.state),
                'reason': leave.name or '',
                'can_approve': can_validate or leave.employee_id.leave_manager_id == self.env.user,
            }

        return {
            'kpis': {
                'pending': len(pending), 'approved': len(approved), 'on_leave': len(on_leave.employee_id),
                'days': round(sum(by_type.values()), 1), 'holidays': len(holidays), 'weekend': weekend,
            },
            'pending': [leave_dict(l) for l in pending],
            'approved': [leave_dict(l) for l in approved],
            'upcoming': [leave_dict(l) for l in upcoming],
            'types': [{'name': k, 'days': round(v, 1)} for k, v in sorted(by_type.items(), key=lambda i: -i[1])],
            'holidays': [{'name': h.name, 'date_from': fields.Date.to_string(h.date_from.date()),
                          'date_to': fields.Date.to_string(h.date_to.date())} for h in holidays],
            'period': [fields.Date.to_string(date_from), fields.Date.to_string(date_to)],
        }

    # ------------------------------------------------------------------ actions

    def _scoped_leave(self, leave_id):
        leave = self.env['hr.leave'].sudo().browse(int(leave_id)).exists()
        if not leave or not self._engine()._check_employees(leave.employee_id.ids):
            raise AccessError(_('You cannot act on this time off request.'))
        return leave.with_env(self.env)

    @api.model
    def approve_leave(self, leave_id):
        """Approve with the user's own rights, so Odoo's approval rules apply."""
        leave = self._scoped_leave(leave_id)
        if leave.state == 'confirm':
            leave.action_approve()
        elif leave.state == 'validate1':
            if hasattr(leave, 'action_validate'):
                leave.action_validate()
            else:
                leave.action_approve()
        else:
            raise UserError(_('This time off request is not waiting for approval.'))
        return leave.sudo().state

    @api.model
    def refuse_leave(self, leave_id):
        leave = self._scoped_leave(leave_id)
        if leave.state not in ('confirm', 'validate1', 'validate'):
            raise UserError(_('This time off request cannot be refused.'))
        leave.action_refuse()
        return leave.sudo().state

    @api.model
    def delete_attendance(self, attendance_id):
        """Delete with the user's own rights after checking the employee is in the user's scope."""
        attendance = self.env['hr.attendance'].sudo().browse(int(attendance_id)).exists()
        if not attendance or not self._engine()._check_employees(attendance.employee_id.ids):
            raise AccessError(_('You cannot delete this attendance.'))
        attendance.with_env(self.env).unlink()
        return True

    @api.model
    def open_employees(self, employee_ids, title=None):
        employees = self._engine()._check_employees(employee_ids or [])
        model = 'hr.employee' if has_access(self.env['hr.employee'], 'read') else 'hr.employee.public'
        return {
            'type': 'ir.actions.act_window', 'name': title or _('Employees'), 'res_model': model,
            'views': [[False, 'list'], [False, 'form']], 'domain': [('id', 'in', employees.ids)],
            'target': 'current',
        }

    @api.model
    def open_attendances(self, employee_id, day=None):
        employee = self._engine()._check_employees([int(employee_id)])
        domain = [('employee_id', '=', employee.id)]
        if day:
            day = fields.Date.to_date(day)
            start = datetime.combine(day, time.min, self._engine()._tz(employee))
            domain += [('check_in', '>=', start.astimezone(UTC).replace(tzinfo=None)),
                       ('check_in', '<', (start + timedelta(days=1)).astimezone(UTC).replace(tzinfo=None))]
        return {
            'type': 'ir.actions.act_window', 'name': _('Attendances of %s', employee.name),
            'res_model': 'hr.attendance', 'views': [[False, 'list'], [False, 'form']], 'domain': domain,
            'context': {'default_employee_id': employee.id}, 'target': 'current',
        }

    @api.model
    def new_attendance_values(self, employee_id, day):
        """Defaults of the Add Attendance wizard for ``day``: the scheduled hours, in the employee's time."""
        engine = self._engine()
        employee = engine._check_employees([int(employee_id)])
        if not employee:
            raise AccessError(_('You cannot add attendances for this employee.'))
        day = fields.Date.to_date(day)
        info = engine._days(employee, day, day)[employee.id][day]
        company = employee.company_id

        def hours(value):
            h, m = value.split(':')
            return int(h) + int(m) / 60

        start = hours(info['start']) if info['start'] else company.axa_default_start
        end = hours(info['end']) if info['end'] else start + (info['scheduled'] or company.axa_default_hours)
        return {
            'default_employee_id': employee.id, 'default_date': fields.Date.to_string(day),
            'default_check_in_time': start, 'default_check_out_time': min(end, 24.0),
        }
