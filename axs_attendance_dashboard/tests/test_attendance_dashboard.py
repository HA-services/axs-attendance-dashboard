import base64
import io
import time as clock
import zipfile
from datetime import date, datetime, timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


def file_bytes(value):
    return value.content if hasattr(value, 'content') else base64.b64decode(value)


def leave_type_field(env):
    return 'holiday_status_id' if 'holiday_status_id' in env['hr.leave']._fields else 'work_entry_type_id'


def make_leave_type(env, name, code):
    if 'hr.leave.type' in env:
        field = env['hr.leave.type']._fields['requires_allocation']
        return env['hr.leave.type'].create({
            'name': name, 'leave_validation_type': 'hr',
            'requires_allocation': 'no' if field.type == 'selection' else False,
        })
    return env['hr.work.entry.type'].create({
        'name': name, 'code': code, 'count_as': 'absence', 'requires_allocation': False,
        'leave_validation_type': 'hr', 'time_off_selectable': True,
    })


def make_calendar(env, name, hours=((8, 12), (13, 17)), days=range(5)):
    Attendance = env['resource.calendar.attendance']
    period = Attendance._fields.get('day_period')
    lines = []
    for day in days:
        for index, (start, stop) in enumerate(hours):
            values = {'name': '%s %s' % (day, index), 'dayofweek': str(day), 'hour_from': start, 'hour_to': stop}
            if 'name' not in Attendance._fields:
                values.pop('name')
            if period is not None and not period.compute:
                values['day_period'] = 'morning' if index == 0 else 'afternoon'
            lines.append((0, 0, values))
    values = {'name': name, 'attendance_ids': lines}
    if 'tz' in env['resource.calendar']._fields:
        values['tz'] = 'UTC'
    return env['resource.calendar'].create(values)


@tagged('post_install', '-at_install', 'axs_attendance_dashboard')
class DashboardCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = 'UTC'
        cls.company = cls.env.company
        cls.company.write({'axa_late_grace': 15, 'axa_early_grace': 15, 'axa_default_start': 9.0,
                           'axa_default_hours': 8.0})
        cls.calendar = make_calendar(cls.env, 'AXA Test 40h')
        Department = cls.env['hr.department']
        cls.ops = Department.create({'name': 'AXA Operations'})
        cls.ops_north = Department.create({'name': 'AXA North', 'parent_id': cls.ops.id})
        cls.sales = Department.create({'name': 'AXA Sales'})
        Employee = cls.env['hr.employee']

        def employee(name, department, calendar=None, email=None):
            return Employee.create({'name': name, 'department_id': department.id, 'tz': 'UTC',
                                    'resource_calendar_id': calendar.id if calendar else False,
                                    'work_email': email})
        cls.anna = employee('AXA Anna', cls.ops, cls.calendar, 'anna@example.com')
        cls.ben = employee('AXA Ben', cls.ops, cls.calendar, 'ben@example.com')
        cls.eva = employee('AXA Eva', cls.ops_north, cls.calendar)
        # Odoo 16 requires a working schedule on every employee; Odoo 19 cannot record attendances without one
        cls.no_calendar = not cls.env['resource.resource']._fields['calendar_id'].required
        cls.carl = employee('AXA Carl', cls.sales, None if cls.no_calendar else cls.calendar)
        cls.dora = employee('AXA Dora', cls.sales, cls.calendar)
        cls.team = cls.anna | cls.ben | cls.eva | cls.carl | cls.dora
        cls.engine = cls.env['axa.attendance.engine']
        cls.dashboard = cls.env['axa.dashboard']
        cls.paid = make_leave_type(cls.env, 'AXA Paid', 'AXAPAID')
        cls.sick = make_leave_type(cls.env, 'AXA Sick', 'AXASICK')
        cls.type_field = leave_type_field(cls.env)

    def att(self, employee, day, start, stop=None):
        values = {'employee_id': employee.id, 'check_in': datetime.combine(day, datetime.min.time()) + timedelta(hours=start)}
        if stop is not None:
            values['check_out'] = datetime.combine(day, datetime.min.time()) + timedelta(hours=stop)
        return self.env['hr.attendance'].create(values)

    def leave(self, employee, start, end, kind=None, approve=True):
        leave = self.env['hr.leave'].create({
            'employee_id': employee.id, self.type_field: (kind or self.paid).id,
            'request_date_from': start, 'request_date_to': end, 'name': 'AXA time off',
            # Odoo 16 fills these in the form only
            'date_from': datetime.combine(start, datetime.min.time()) + timedelta(hours=8),
            'date_to': datetime.combine(end, datetime.min.time()) + timedelta(hours=17),
        })
        if not approve and leave.state != 'confirm':
            # Odoo 20 approves the requests of time off officers at once; simulate an employee request
            self.env.cr.execute("UPDATE hr_leave SET state = 'confirm' WHERE id = %s", (leave.id,))
            leave.invalidate_recordset()
        if approve:
            leave.action_approve()
            if leave.state == 'validate1':
                (leave.action_validate if hasattr(leave, 'action_validate') else leave.action_approve)()
        return leave

    def holiday(self, day, calendar=False):
        return self.env['resource.calendar.leaves'].create({
            'name': 'AXA Founders Day', 'calendar_id': calendar and calendar.id, 'company_id': self.company.id,
            'date_from': datetime.combine(day, datetime.min.time()),
            'date_to': datetime.combine(day, datetime.min.time()) + timedelta(hours=23, minutes=59),
        })

    def march(self):
        """A past month with every kind of day for Anna: March 2025 starts on a Saturday."""
        d = date(2025, 3, 3)  # Monday
        self.att(self.anna, d, 8 + 5 / 60, 17)                       # on time (5 minutes, inside the grace)
        self.att(self.anna, d + timedelta(days=1), 8.5, 17)          # late 30 minutes
        self.att(self.anna, d + timedelta(days=2), 8, 16)            # early departure 60 minutes
        # Thursday 6: absent
        self.att(self.anna, d + timedelta(days=4), 8, 12)            # two attendances, 10.5 hours without lunch
        self.att(self.anna, d + timedelta(days=4), 12.5, 19.5)
        self.att(self.anna, d + timedelta(days=5), 10, 12)           # Saturday: worked on a day off
        self.holiday(date(2025, 3, 10))
        self.leave(self.anna, date(2025, 3, 11), date(2025, 3, 12))
        return {'year': 2025, 'month': 3}


@tagged('post_install', '-at_install', 'axs_attendance_dashboard')
class TestEngine(DashboardCase):

    def test_day_statuses(self):
        self.march()
        days = self.engine._days(self.anna, date(2025, 3, 1), date(2025, 3, 31))[self.anna.id]
        d = lambda n: days[date(2025, 3, n)]
        self.assertEqual(d(1)['status'], 'off')
        self.assertEqual((d(3)['status'], d(3)['late'], d(3)['early']), ('present', 0, 0))
        self.assertEqual((d(3)['start'], d(3)['end'], d(3)['scheduled']), ('08:00', '17:00', 8.0))
        self.assertEqual((d(4)['late'], d(4)['check_in']), (30, '08:30'))
        self.assertEqual((d(5)['early'], d(5)['check_out']), (60, '16:00'))
        self.assertEqual(d(6)['status'], 'absent')
        # 08:00-12:00 and 12:30-19:30 minus the 12:00-13:00 break of the schedule
        self.assertEqual((d(7)['worked'], d(7)['overtime'], len(d(7)['attendances'])), (10.5, 2.5, 2))
        self.assertEqual(d(3)['worked'], 7.92)
        self.assertEqual((d(7)['check_in'], d(7)['check_out']), ('08:00', '19:30'))
        self.assertEqual((d(8)['status'], d(8)['overtime']), ('present', 2.0))
        self.assertEqual((d(10)['status'], d(10)['holiday']), ('holiday', 'AXA Founders Day'))
        self.assertEqual((d(11)['status'], d(11)['leave']), ('leave', 'AXA Paid'))
        self.assertEqual(d(12)['status'], 'leave')
        self.assertEqual(d(13)['status'], 'absent')
        self.assertEqual(d(16)['status'], 'off')

    def test_summary(self):
        self.march()
        days = self.engine._days(self.anna, date(2025, 3, 1), date(2025, 3, 31))[self.anna.id]
        s = self.engine._summary(days)
        # 21 weekdays, one of them a public holiday
        self.assertEqual(s['working_days'], 20)
        self.assertEqual(s['leave_days'], 2)
        self.assertEqual(s['expected_days'], 18)
        self.assertEqual(s['present_days'], 5)
        self.assertEqual(s['present_expected'], 4)
        self.assertEqual(s['absent_days'], 14)
        self.assertEqual((s['late_count'], s['late_minutes'], s['early_count']), (1, 30, 1))
        self.assertAlmostEqual(s['worked_hours'], 7.92 + 7.5 + 7 + 10.5 + 2, delta=0.02)
        self.assertAlmostEqual(s['overtime_hours'], 2.5 + 2, delta=0.02)
        self.assertEqual(s['attendance_rate'], round(400 / 18, 1))
        self.assertEqual(s['holiday_days'], 1)

    def test_grace_and_default_schedule(self):
        monday = date(2025, 3, 3)
        self.att(self.dora, monday, 8 + 20 / 60, 17)
        days = self.engine._days(self.dora, monday, monday)[self.dora.id]
        self.assertEqual(days[monday]['late'], 20)
        self.company.axa_late_grace = 30
        days = self.engine._days(self.dora, monday, monday)[self.dora.id]
        self.assertEqual(days[monday]['late'], 0)
        with self.assertRaises(Exception):
            self.company.axa_default_hours = 20
        if not self.no_calendar:
            return
        days = self.engine._days(self.carl, monday, monday + timedelta(days=6))[self.carl.id]
        self.assertEqual((days[monday]['start'], days[monday]['end'], days[monday]['scheduled']), ('09:00', '17:00', 8.0))
        self.assertEqual(days[monday]['status'], 'absent')
        self.assertEqual(days[monday + timedelta(days=5)]['status'], 'off')
        self.company.write({'axa_work_sat': True, 'axa_default_start': 7.5, 'axa_default_hours': 6})
        days = self.engine._days(self.carl, monday, monday + timedelta(days=6))[self.carl.id]
        self.assertEqual(days[monday]['end'], '13:30')
        self.assertEqual(days[monday + timedelta(days=5)]['status'], 'absent')

    def test_holiday_of_other_calendar_and_partial_leave(self):
        other = make_calendar(self.env, 'AXA Other')
        self.holiday(date(2025, 3, 4), other)
        self.env['hr.leave'].search([('employee_id', '=', self.anna.id)]).unlink()
        leave = self.env['hr.leave'].create({
            'employee_id': self.anna.id, self.type_field: self.sick.id, 'name': 'Half day',
            'request_date_from': date(2025, 3, 5), 'request_date_to': date(2025, 3, 5),
            'date_from': datetime(2025, 3, 5, 8), 'date_to': datetime(2025, 3, 5, 17),
        })
        leave.action_approve()
        # half a day: Odoo versions compute half days differently, so the period is set directly
        self.env.cr.execute("UPDATE hr_leave SET date_from = %s, date_to = %s WHERE id = %s",
                            (datetime(2025, 3, 5, 8), datetime(2025, 3, 5, 12), leave.id))
        leave.invalidate_recordset() if hasattr(leave, 'invalidate_recordset') else leave.invalidate_cache()
        days = self.engine._days(self.anna, date(2025, 3, 4), date(2025, 3, 5))[self.anna.id]
        self.assertEqual(days[date(2025, 3, 4)]['status'], 'absent')
        self.assertTrue(days[date(2025, 3, 5)]['leave_partial'])
        self.assertEqual(days[date(2025, 3, 5)]['status'], 'absent')
        self.att(self.anna, date(2025, 3, 5), 13, 17)
        days = self.engine._days(self.anna, date(2025, 3, 5), date(2025, 3, 5))[self.anna.id]
        info = days[date(2025, 3, 5)]
        self.assertEqual((info['status'], info['late'], info['overtime']), ('present', 0, 0.0))
        self.assertEqual(self.engine._summary(days)['leave_days'], 0.5)

    def test_not_yet_in(self):
        now = datetime.now()
        if now.hour >= 21:
            return  # needs a start time later today
        start = now.hour + 2
        calendar = make_calendar(self.env, 'AXA Late Shift', hours=((start, start + 1),), days=range(7))
        self.dora.resource_calendar_id = calendar
        today = now.date()
        info = self.engine._days(self.dora, today, today)[self.dora.id][today]
        self.assertEqual(info['status'], 'upcoming')
        self.assertEqual(self.dashboard.get_today({'employee_id': self.dora.id})['kpis']['upcoming'], 1)
        self.company.axa_late_grace = 0
        calendar.attendance_ids.write({'hour_from': max(now.hour - 2, 0), 'hour_to': max(now.hour - 1, 1)})
        info = self.engine._days(self.dora, today, today)[self.dora.id][today]
        if now.hour >= 2:
            self.assertEqual(info['status'], 'absent')

    def test_today_and_missing_checkout(self):
        now = datetime.now().replace(microsecond=0)
        self.env['hr.attendance'].create({'employee_id': self.anna.id, 'check_in': now - timedelta(hours=2)})
        self.env['hr.attendance'].create({'employee_id': self.ben.id, 'check_in': now - timedelta(days=3)})
        result = self.dashboard.get_today({'department_id': self.ops.id})
        self.assertEqual(result['kpis']['total'], 3)
        row = next(r for r in result['rows'] if r['id'] == self.anna.id)
        self.assertEqual(row['status'], 'present')
        self.assertTrue(row['open'])
        self.assertTrue(0.95 <= row['worked'] <= 2.05, row['worked'])  # less the lunch break if it falls inside
        self.assertEqual(result['kpis']['checked_in'], 1)
        self.assertEqual(result['kpis']['present'], 1)
        self.assertEqual(result['kpis']['missing_out'], 1)
        self.assertEqual(result['missing'][0]['employee_id'], self.ben.id)
        self.assertTrue(any(e['employee_id'] == self.anna.id and e['kind'] == 'in' for e in result['recent']))
        days = self.engine._days(self.ben, (now - timedelta(days=3)).date(), (now - timedelta(days=3)).date())
        self.assertTrue(days[self.ben.id][(now - timedelta(days=3)).date()]['missing_out'])


@tagged('post_install', '-at_install', 'axs_attendance_dashboard')
class TestDashboard(DashboardCase):

    def test_filters_and_scope(self):
        filters = self.dashboard.get_filters()
        ids = {e['id'] for e in filters['employees']}
        self.assertTrue(self.team.ids and set(self.team.ids) <= ids)
        eva = next(e for e in filters['employees'] if e['id'] == self.eva.id)
        self.assertIn(self.ops.id, eva['departments'])
        user = new_test_user(self.env, login='axa_lead', groups='base.group_user')
        self.ben.user_id = user
        scoped = self.engine.with_user(user)._allowed_employees()
        self.assertEqual(scoped & self.team, self.anna | self.ben | self.eva)
        meta = self.dashboard.with_user(user).get_filters()
        self.assertFalse(meta['all_access'])
        self.assertFalse(meta['can_mail'])
        self.assertEqual(meta['self_employee'], self.ben.id)
        self.sales.manager_id = self.ben
        self.assertIn(self.carl, self.engine.with_user(user)._allowed_employees())
        nobody = new_test_user(self.env, login='axa_nobody', groups='base.group_user')
        self.assertFalse(self.engine.with_user(nobody)._allowed_employees())
        self.assertFalse(self.dashboard.with_user(nobody).get_today({})['rows'])
        self.assertFalse(self.dashboard.with_user(nobody).get_calendar({})['employee'])

    def test_access_on_actions(self):
        filters = self.march()
        user = new_test_user(self.env, login='axa_reader', groups='base.group_user')
        self.ben.user_id = user
        dora_att = self.att(self.dora, date(2025, 3, 3), 9, 17)
        with self.assertRaises(AccessError):
            self.dashboard.with_user(user).delete_attendance(dora_att.id)
        anna_att = self.env['hr.attendance'].search([('employee_id', '=', self.anna.id)], limit=1)
        with self.assertRaises(AccessError):
            # in scope, but a plain employee has no right to delete attendances
            self.dashboard.with_user(user).delete_attendance(anna_att.id)
        with self.assertRaises(AccessError):
            self.dashboard.with_user(user).new_attendance_values(self.carl.id, '2025-03-03')
        cal = self.dashboard.with_user(user).get_calendar(filters, self.carl.id)
        self.assertEqual(cal['employee']['id'], self.ben.id)
        action = self.dashboard.with_user(user).open_employees((self.carl | self.anna).ids)
        self.assertEqual(action['domain'], [('id', 'in', self.anna.ids)])
        self.assertTrue(self.dashboard.delete_attendance(anna_att.id))
        self.assertFalse(anna_att.exists())

    def test_calendar(self):
        filters = self.march()
        cal = self.dashboard.get_calendar(filters, self.anna.id)
        self.assertEqual(cal['employee']['schedule'], 'AXA Test 40h')
        self.assertTrue(all(len(w) == 7 for w in cal['weeks']))
        cells = {c['date']: c for w in cal['weeks'] for c in w}
        self.assertIn('2025-03-31', cells)
        self.assertFalse(cells[min(cells)]['in_month'] and min(cells) != '2025-03-01')
        self.assertEqual(cells['2025-03-04']['late'], 30)
        self.assertEqual(cells['2025-03-11']['status'], 'leave')
        self.assertEqual(cal['summary']['late_count'], 1)
        self.assertTrue(cal['can_edit'] and cal['can_delete'] and cal['can_create'])
        values = self.dashboard.new_attendance_values(self.anna.id, '2025-03-06')
        self.assertEqual((values['default_check_in_time'], values['default_check_out_time']), (8.0, 17.0))
        wizard = self.env['axa.attendance.wizard'].with_context(**values).create({})
        wizard.action_create()
        days = self.engine._days(self.anna, date(2025, 3, 6), date(2025, 3, 6))[self.anna.id]
        self.assertEqual((days[date(2025, 3, 6)]['check_in'], days[date(2025, 3, 6)]['check_out']), ('08:00', '17:00'))
        self.anna.tz = 'Asia/Karachi'
        values = self.dashboard.new_attendance_values(self.anna.id, '2025-03-14')
        self.env['axa.attendance.wizard'].with_context(**values).create({'check_in_time': 9.5}).action_create()
        att = self.env['hr.attendance'].search([('employee_id', '=', self.anna.id)], order='check_in desc', limit=1)
        self.assertEqual(att.check_in, datetime(2025, 3, 14, 4, 30))
        self.anna.tz = 'UTC'
        with self.assertRaises(UserError):
            self.env['axa.attendance.wizard'].create({'employee_id': self.anna.id, 'date': date(2025, 3, 17),
                                                      'check_in_time': 10, 'check_out_time': 9}).action_create()
        user = new_test_user(self.env, login='axa_adder', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.env['axa.attendance.wizard'].with_user(user).create({
                'employee_id': self.dora.id, 'date': date(2025, 3, 17), 'check_in_time': 9,
                'check_out_time': 17}).action_create()
        if self.no_calendar:
            values = self.dashboard.new_attendance_values(self.carl.id, '2025-03-06')
            self.assertEqual(values['default_check_in_time'], 9.0)
        action = self.dashboard.open_attendances(self.anna.id, '2025-03-07')
        self.assertEqual(self.env['hr.attendance'].search_count(action['domain']), 2)

    def test_overview(self):
        filters = self.march()
        self.att(self.ben, date(2025, 3, 3), 8, 17)
        result = self.dashboard.get_overview(dict(filters, department_id=self.ops.id))
        self.assertEqual(result['kpis']['employees'], 3)
        self.assertEqual(result['kpis']['working_days'], 20)
        # working days only: weekends (Anna's Saturday included) and the holiday are left out
        self.assertEqual(len(result['trend']), 20)
        self.assertEqual(len(result['daily']), 31)
        monday = next(t for t in result['trend'] if t['date'] == '2025-03-03')
        self.assertEqual((monday['present'], monday['expected']), (2, 3))
        self.assertEqual(sum(w['hours'] for w in result['weekly']), round(sum(d['hours'] for d in result['daily']), 1))
        names = {d['name'] for d in result['departments']}
        self.assertEqual(names, {'AXA Operations', 'AXA North'})
        self.assertEqual(result['top'][0]['id'], self.anna.id)
        self.assertEqual(result['kpis']['late'], 1)
        expected = sum(r['expected_days'] for r in result['rows'])
        present = sum(r['present_expected'] for r in result['rows'])
        self.assertEqual(result['kpis']['attendance_rate'], round(100 * present / expected, 1))
        empty = self.dashboard.get_overview(dict(filters, department_id=self.sales.id, employee_id=self.anna.id))
        self.assertEqual(empty['kpis']['employees'], 0)

    def test_leaves(self):
        filters = self.march()
        pending = self.leave(self.ben, date(2025, 3, 20), date(2025, 3, 21), self.sick, approve=False)
        other = self.leave(self.dora, date(2025, 3, 24), date(2025, 3, 24), approve=False)
        result = self.dashboard.get_leaves(dict(filters, department_id=self.ops.id))
        self.assertEqual([p['id'] for p in result['pending']], pending.ids)
        self.assertTrue(result['pending'][0]['can_approve'])
        self.assertEqual(result['kpis']['approved'], 1)
        self.assertEqual(result['types'], [{'name': 'AXA Paid', 'days': 2.0}])
        self.assertEqual(result['kpis']['holidays'], 1)
        self.assertEqual(result['kpis']['weekend'], 10)
        self.assertEqual(self.dashboard.approve_leave(pending.id), 'validate')
        with self.assertRaises(UserError):
            self.dashboard.approve_leave(pending.id)
        self.assertEqual(self.dashboard.refuse_leave(other.id), 'refuse')
        user = new_test_user(self.env, login='axa_lead2', groups='base.group_user')
        self.ben.user_id = user
        third = self.leave(self.dora, date(2025, 3, 25), date(2025, 3, 25), approve=False)
        with self.assertRaises(AccessError):
            self.dashboard.with_user(user).approve_leave(third.id)
        days = self.engine._days(self.ben, date(2025, 3, 20), date(2025, 3, 20))[self.ben.id]
        self.assertEqual(days[date(2025, 3, 20)]['status'], 'leave')

    def test_hours_without_set_times(self):
        Attendance = self.env['resource.calendar.attendance']
        if 'duration_based' not in Attendance._fields:
            return
        lines = [{'dayofweek': str(d), 'duration_hours': 8, 'hour_from': 0, 'hour_to': 0} for d in range(5)]
        if 'name' in Attendance._fields:
            for line in lines:
                line['name'] = 'Day %s' % line['dayofweek']
        try:
            with self.env.cr.savepoint():
                calendar = self.env['resource.calendar'].create({
                    'name': 'AXA Durations', 'attendance_ids': [(0, 0, line) for line in lines]})
        except ValidationError:
            return  # Odoo 19 needs set times on attendance lines
        if not all(calendar.attendance_ids.mapped('duration_based')):
            return
        self.dora.resource_calendar_id = calendar
        self.att(self.dora, date(2025, 3, 3), 13, 18)
        days = self.engine._days(self.dora, date(2025, 3, 3), date(2025, 3, 4))[self.dora.id]
        monday = days[date(2025, 3, 3)]
        self.assertEqual((monday['start'], monday['late'], monday['early'], monday['scheduled']), (False, 0, 0, 8.0))
        self.assertEqual(monday['worked'], 5.0)
        self.assertEqual(days[date(2025, 3, 4)]['status'], 'absent')

    def test_flexible_schedule(self):
        Calendar = self.env['resource.calendar']
        if 'flexible_hours' in Calendar._fields:
            values = {'flexible_hours': True}
        elif 'calendar_type' in Calendar._fields:
            values = {'calendar_type': 'undefined', 'attendance_ids': [(5, 0, 0)]}
        else:
            return
        flexible = Calendar.create(dict(values, name='AXA Flexible', hours_per_day=6))
        self.dora.resource_calendar_id = flexible
        self.att(self.dora, date(2025, 3, 3), 11, 15)
        days = self.engine._days(self.dora, date(2025, 3, 3), date(2025, 3, 4))[self.dora.id]
        self.assertEqual((days[date(2025, 3, 3)]['late'], days[date(2025, 3, 3)]['start']), (0, False))
        self.assertEqual(days[date(2025, 3, 3)]['scheduled'], 6.0)
        self.assertEqual(days[date(2025, 3, 4)]['status'], 'absent')


@tagged('post_install', '-at_install', 'axs_attendance_dashboard')
class TestReports(DashboardCase):

    def _wizard(self, **values):
        values.setdefault('date_from', date(2025, 3, 1))
        values.setdefault('date_to', date(2025, 3, 31))
        return self.env['axa.report.wizard'].create(values)

    def test_excel(self):
        self.march()
        wizard = self._wizard(department_id=self.ops.id)
        action = wizard.action_excel()
        self.assertIn('/web/content/', action['url'])
        content = file_bytes(wizard.file)
        with zipfile.ZipFile(io.BytesIO(content)) as book:
            names = book.namelist()
            self.assertIn('xl/worksheets/sheet2.xml', names)
            strings = book.read('xl/sharedStrings.xml').decode()
        self.assertIn('AXA Anna', strings)
        self.assertIn('AXA Eva', strings)
        self.assertNotIn('AXA Carl', strings)
        self.assertIn('AXA Founders Day', strings)
        wizard = self._wizard(employee_ids=[(6, 0, self.carl.ids)], include_details=False)
        wizard.action_excel()
        with zipfile.ZipFile(io.BytesIO(file_bytes(wizard.file))) as book:
            self.assertNotIn('xl/worksheets/sheet2.xml', book.namelist())
        with self.assertRaises(UserError):
            self._wizard(date_from=date(2025, 3, 31), date_to=date(2025, 3, 1))
        with self.assertRaises(UserError):
            self._wizard(department_id=self.sales.id, employee_ids=[(6, 0, self.anna.ids)]).action_excel()

    def test_pdf_values_are_scoped(self):
        self.march()
        wizard = self._wizard(employee_ids=[(6, 0, (self.anna | self.carl).ids)])
        action = wizard.action_pdf()
        self.assertEqual(action['report_name'], 'axs_attendance_dashboard.report_attendance_summary')
        self.assertEqual(set(action['data']['employee_ids']), set((self.anna | self.carl).ids))
        report = self.env['report.axs_attendance_dashboard.report_attendance_summary']
        values = report._get_report_values(None, action['data'])
        self.assertEqual({r['name'] for r in values['rows']}, {'AXA Anna', 'AXA Carl'})
        self.assertEqual(len(values['details'][self.anna.id]), 31)
        user = new_test_user(self.env, login='axa_pdf', groups='base.group_user')
        self.ben.user_id = user
        values = report.with_user(user)._get_report_values(None, action['data'])
        self.assertEqual([r['name'] for r in values['rows']], ['AXA Anna'])
        html = self.env['ir.qweb']._render('axs_attendance_dashboard.report_attendance_summary', dict(
            values, docs=self.anna, doc_ids=self.anna.ids, doc_model='hr.employee'))
        self.assertIn('AXA Anna', str(html))
        self.assertIn('Attendance Summary', str(html))

    def test_summary_emails(self):
        self.march()
        Mail = self.env['mail.mail']
        before = Mail.search([]).ids
        wizard = self.env['axa.mail.wizard'].create({'month': '3', 'year': '2025', 'attach_pdf': False,
                                                     'employee_ids': [(6, 0, (self.anna | self.ben | self.eva).ids)]})
        self.assertEqual(wizard.missing_email_count, 1)
        result = wizard.action_send()
        self.assertIn('2', result['params']['message'])
        mails = Mail.search([('id', 'not in', before)])
        self.assertEqual(sorted(mails.mapped('email_to')), ['anna@example.com', 'ben@example.com'])
        anna = mails.filtered(lambda m: m.email_to == 'anna@example.com')
        self.assertIn('AXA Anna', anna.body_html)
        self.assertIn('Late check-ins', anna.body_html)
        self.assertIn('March', anna.subject)
        user = new_test_user(self.env, login='axa_mailer', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.env['axa.mail.wizard'].with_user(user).create({'month': '3', 'year': '2025',
                                                               'employee_ids': [(6, 0, self.anna.ids)]})

    def test_monthly_cron_and_pdf_attachment(self):
        self.company.write({'axa_monthly_email': True, 'axa_email_attach_pdf': True})
        others = self.env['hr.employee'].search([('company_id', '=', self.company.id), ('id', 'not in', self.team.ids)])
        others.write({'work_email': False})
        Mail = self.env['mail.mail']
        before = Mail.search([]).ids
        self.env['axa.mail.wizard']._cron_monthly_summaries()
        mails = Mail.search([('id', 'not in', before)])
        self.assertEqual(sorted(mails.mapped('email_to')), ['anna@example.com', 'ben@example.com'])
        self.assertTrue(all(m.attachment_ids and m.attachment_ids.mimetype == 'application/pdf' for m in mails))
        self.company.axa_monthly_email = False
        before = Mail.search([]).ids
        self.env['axa.mail.wizard']._cron_monthly_summaries()
        self.assertFalse(Mail.search([('id', 'not in', before)]))

    def test_settings_and_menus(self):
        settings = self.env['res.config.settings'].create({'axa_late_grace': 5, 'axa_refresh_seconds': 0})
        settings.execute()
        self.assertEqual((self.company.axa_late_grace, self.company.axa_refresh_seconds), (5, 0))
        with self.assertRaises(Exception):
            self.company.axa_refresh_seconds = 5
        action = self.env.ref('axs_attendance_dashboard.action_attendance_dashboard')
        self.assertEqual(action.tag, 'axs_attendance_dashboard.dashboard')
        cron = self.env.ref('axs_attendance_dashboard.cron_monthly_summaries')
        self.assertEqual(cron.interval_type, 'months')

    def test_large_dataset(self):
        employees = self.env['hr.employee'].create([
            {'name': 'AXA Load %03d' % i, 'department_id': self.ops.id, 'resource_calendar_id': self.calendar.id,
             'tz': 'UTC'} for i in range(150)])
        values = []
        for employee in employees:
            for offset in range(21):
                day = date(2025, 3, 3) + timedelta(days=offset)
                if day.weekday() < 5:
                    values.append({'employee_id': employee.id, 'check_in': datetime(day.year, day.month, day.day, 8),
                                   'check_out': datetime(day.year, day.month, day.day, 16, 30)})
        self.env['hr.attendance'].create(values)
        start = clock.time()
        result = self.dashboard.get_overview({'year': 2025, 'month': 3, 'department_id': self.ops.id})
        elapsed = clock.time() - start
        self.assertEqual(result['kpis']['employees'], 153)
        self.assertEqual(result['kpis']['early'], 150 * 15)
        self.assertLess(elapsed, 30)
