import logging
from datetime import date, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


def month_bounds(year, month):
    start = date(int(year), int(month), 1)
    return start, (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)


class AttendanceMailWizard(models.TransientModel):
    _name = 'axa.mail.wizard'
    _description = 'Send Attendance Summaries'

    def _default_month(self):
        return str((fields.Date.context_today(self).replace(day=1) - timedelta(days=1)).month)

    def _default_year(self):
        return str((fields.Date.context_today(self).replace(day=1) - timedelta(days=1)).year)

    def _year_selection(self):
        year = fields.Date.context_today(self).year
        return [(str(y), str(y)) for y in range(year - 3, year + 2)]

    month = fields.Selection([(str(m), date(2000, m, 1).strftime('%B')) for m in range(1, 13)], 'Month',
                             required=True, default=_default_month)
    year = fields.Selection('_year_selection', 'Year', required=True, default=_default_year)
    employee_ids = fields.Many2many('hr.employee', string='Employees', required=True)
    attach_pdf = fields.Boolean('Attach PDF', default=lambda self: self.env.company.axa_email_attach_pdf)
    missing_email_count = fields.Integer('Without Work Email', compute='_compute_missing_email')

    @api.depends('employee_ids')
    def _compute_missing_email(self):
        for wizard in self:
            wizard.missing_email_count = len(wizard.employee_ids.filtered(lambda e: not e.work_email))

    def action_send(self):
        self.ensure_one()
        employees = self.env['axa.attendance.engine']._check_employees(self.employee_ids.ids)
        date_from, date_to = month_bounds(self.year, self.month)
        sent, skipped = self._send_summaries(employees, date_from, date_to, self.attach_pdf)
        message = _('%(sent)s summary emails queued.', sent=sent)
        if skipped:
            message += ' ' + _('%(count)s employees have no work email and were skipped.', count=skipped)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _('Attendance Summaries'), 'message': message, 'type': 'success',
                       'sticky': False, 'next': {'type': 'ir.actions.act_window_close'}},
        }

    @api.model
    def _send_summaries(self, employees, date_from, date_to, attach_pdf=True):
        engine = self.env['axa.attendance.engine']
        employees = employees.sudo()
        with_email = employees.filtered('work_email')
        data = engine._report_data(with_email, date_from, date_to) if with_email else {'rows': [], 'details': {}}
        rows = {row['id']: row for row in data['rows']}
        labels = self.env['axa.dashboard']._labels()
        Mail = self.env['mail.mail'].sudo()
        report = 'axs_attendance_dashboard.action_report_attendance_summary'
        period = '%s - %s' % (date_from.strftime('%B'), date_from.year)
        for employee in with_email:
            company = employee.company_id
            body = self.env['ir.qweb']._render('axs_attendance_dashboard.mail_attendance_summary', {
                'employee': employee, 'row': rows[employee.id], 'days': data['details'][employee.id],
                'period': period, 'company': company, 'labels': labels,
            })
            values = {
                'subject': _('Attendance summary %(period)s', period=period),
                'body_html': body,
                'email_to': employee.work_email,
                'email_from': company.email_formatted or self.env.user.email_formatted,
                'auto_delete': True,
                'model': 'hr.employee', 'res_id': employee.id,
            }
            if attach_pdf:
                pdf, _type = self.env['ir.actions.report'].sudo()._render_qweb_pdf(report, data={
                    'employee_ids': employee.ids, 'date_from': fields.Date.to_string(date_from),
                    'date_to': fields.Date.to_string(date_to), 'details': True,
                })
                attachment = self.env['ir.attachment'].sudo().create({
                    'name': 'attendance_%s_%s.pdf' % (date_from.strftime('%Y_%m'), employee.id),
                    'raw': pdf, 'mimetype': 'application/pdf',
                    'res_model': 'hr.employee', 'res_id': employee.id,
                })
                values['attachment_ids'] = [(4, attachment.id)]
            Mail.create(values)
        return len(with_email), len(employees) - len(with_email)

    @api.model
    def _cron_monthly_summaries(self):
        """Send last month's summary to every active employee with a work email, for the companies that turned
        it on."""
        today = fields.Date.context_today(self)
        last = today.replace(day=1) - timedelta(days=1)
        date_from, date_to = month_bounds(last.year, last.month)
        for company in self.env['res.company'].sudo().search([('axa_monthly_email', '=', True)]):
            employees = self.env['hr.employee'].sudo().search([('company_id', '=', company.id)])
            sent, skipped = self.with_company(company)._send_summaries(
                employees, date_from, date_to, company.axa_email_attach_pdf)
            _logger.info('Attendance summaries for %s: %s queued, %s without email', company.name, sent, skipped)
