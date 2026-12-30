import base64
import io
from datetime import timedelta

import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AttendanceReportWizard(models.TransientModel):
    _name = 'axa.report.wizard'
    _description = 'Attendance Report'

    def _default_from(self):
        return fields.Date.context_today(self).replace(day=1)

    def _default_to(self):
        start = fields.Date.context_today(self).replace(day=1)
        return (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)

    date_from = fields.Date('From', required=True, default=_default_from)
    date_to = fields.Date('To', required=True, default=_default_to)
    company_id = fields.Many2one('res.company', 'Company', domain=lambda self: [('id', 'in', self.env.companies.ids)])
    department_id = fields.Many2one('hr.department', 'Department')
    employee_ids = fields.Many2many('hr.employee', string='Employees',
                                    help='Leave empty for every employee you can see on the dashboard.')
    include_details = fields.Boolean('Daily Details', default=True,
                                     help='Add one line per employee and day to the report.')
    file = fields.Binary('File', readonly=True, attachment=False)
    filename = fields.Char('File Name', readonly=True)

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for wizard in self:
            if wizard.date_to < wizard.date_from:
                raise UserError(_('The end date must be after the start date.'))
            if (wizard.date_to - wizard.date_from).days > 366:
                raise UserError(_('A report covers at most one year.'))

    def _employees(self):
        self.ensure_one()
        engine = self.env['axa.attendance.engine']
        employees = engine._scope({'company_id': self.company_id.id, 'department_id': self.department_id.id})
        if self.employee_ids:
            employees = employees.filtered(lambda e: e in self.employee_ids.sudo())
        if not employees:
            raise UserError(_('There is no employee to report on with these filters.'))
        return employees

    def _report_payload(self):
        return {'employee_ids': self._employees().ids, 'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to), 'details': self.include_details}

    def action_pdf(self):
        self.ensure_one()
        return self.env.ref('axs_attendance_dashboard.action_report_attendance_summary').report_action(
            None, data=self._report_payload(), config=False)

    def action_excel(self):
        self.ensure_one()
        data = self.env['axa.attendance.engine']._report_data(self._employees(), self.date_from, self.date_to)
        content = self._xlsx(data, self.include_details)
        self.write({
            'file': base64.b64encode(content).decode(),
            'filename': 'attendance_%s_%s.xlsx' % (self.date_from, self.date_to),
        })
        return {
            'type': 'ir.actions.act_url', 'target': 'self',
            'url': '/web/content/?model=%s&id=%s&field=file&filename_field=filename&download=true' % (
                self._name, self.id),
        }

    @api.model
    def _xlsx(self, data, include_details=True):
        labels = self.env['axa.dashboard']._labels()
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        title = book.add_format({'bold': True, 'font_size': 14})
        head = book.add_format({'bold': True, 'bg_color': '#E6F0F7', 'border': 1, 'text_wrap': True,
                                'valign': 'vcenter'})
        cell = book.add_format({'border': 1})
        num = book.add_format({'border': 1, 'num_format': '0.00'})
        pct = book.add_format({'border': 1, 'num_format': '0.0"%"'})
        sheet = book.add_worksheet(_('Summary'))
        sheet.write(0, 0, _('Attendance Summary'), title)
        sheet.write(1, 0, _('Period: %(start)s to %(end)s', start=data['date_from'], end=data['date_to']))
        columns = [
            (_('Employee'), 'name', cell, 28), (_('Department'), 'department', cell, 20),
            (_('Working Days'), 'working_days', cell, 10), (_('Expected Days'), 'expected_days', cell, 10),
            (_('Present'), 'present_days', cell, 9), (_('Absent'), 'absent_days', cell, 9),
            (_('Leave Days'), 'leave_days', num, 9), (_('Holidays'), 'holiday_days', cell, 9),
            (_('Late Check-ins'), 'late_count', cell, 10), (_('Late Minutes'), 'late_minutes', cell, 10),
            (_('Early Departures'), 'early_count', cell, 11), (_('Missing Check-outs'), 'missing_out', cell, 11),
            (_('Worked Hours'), 'worked_hours', num, 10), (_('Overtime Hours'), 'overtime_hours', num, 10),
            (_('Attendance Rate'), 'attendance_rate', pct, 11),
        ]
        for col, (label, _key, _fmt, width) in enumerate(columns):
            sheet.write(3, col, label, head)
            sheet.set_column(col, col, width)
        sheet.set_row(3, 32)
        for row, values in enumerate(data['rows'], start=4):
            for col, (_label, key, fmt, _width) in enumerate(columns):
                value = values[key]
                sheet.write(row, col, '' if value is None else value, fmt)
        sheet.freeze_panes(4, 1)
        sheet.autofilter(3, 0, 3 + len(data['rows']), len(columns) - 1)
        if include_details:
            detail = book.add_worksheet(_('Daily Details'))
            heads = [_('Employee'), _('Date'), _('Status'), _('Scheduled Hours'), _('Start'), _('End'),
                     _('Check In'), _('Check Out'), _('Worked Hours'), _('Late Minutes'), _('Early Minutes'),
                     _('Overtime Hours'), _('Time Off or Holiday')]
            for col, label in enumerate(heads):
                detail.write(0, col, label, head)
            detail.set_column(0, 0, 28)
            detail.set_column(1, 12, 12)
            row = 1
            names = {r['id']: r['name'] for r in data['rows']}
            for employee_id, days in data['details'].items():
                for info in days:
                    detail.write_row(row, 0, [
                        names[employee_id], info['date'], labels.get(info['status'], info['status']),
                        info['scheduled'], info['start'] or '', info['end'] or '', info['check_in'] or '',
                        info['check_out'] or '', info['worked'], info['late'] or '', info['early'] or '',
                        info['overtime'], info['holiday'] or info['leave'] or '',
                    ], cell)
                    row += 1
            detail.freeze_panes(1, 1)
            detail.autofilter(0, 0, max(row - 1, 1), len(heads) - 1)
        book.close()
        return output.getvalue()
