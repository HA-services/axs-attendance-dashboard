from odoo import _, api, fields, models

from ..models.dashboard import WEEKDAYS


class AttendanceSummaryReport(models.AbstractModel):
    _name = 'report.axs_attendance_dashboard.report_attendance_summary'
    _description = 'Attendance Summary Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        engine = self.env['axa.attendance.engine']
        ids = [int(i) for i in data.get('employee_ids') or []]
        employees = self.env['hr.employee'].sudo().browse(ids).exists() if self.env.su else \
            engine._check_employees(ids)
        date_from = fields.Date.to_date(data.get('date_from')) or fields.Date.context_today(self).replace(day=1)
        date_to = fields.Date.to_date(data.get('date_to')) or date_from
        values = engine._report_data(employees, date_from, date_to)
        companies = employees.company_id or self.env.company
        return {
            'doc_ids': employees.ids, 'doc_model': 'hr.employee', 'docs': employees,
            'rows': values['rows'], 'details': values['details'] if data.get('details') else {},
            'date_from': date_from, 'date_to': date_to, 'labels': self.env['axa.dashboard']._labels(),
            'company': companies[:1], 'weekdays': [_(d) for d in WEEKDAYS],
        }
