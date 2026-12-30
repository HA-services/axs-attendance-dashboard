from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    axa_late_grace = fields.Integer('Late Grace (minutes)', default=15)
    axa_early_grace = fields.Integer('Early Departure Grace (minutes)', default=15)
    axa_default_start = fields.Float('Default Start Time', default=9.0)
    axa_default_hours = fields.Float('Default Hours per Day', default=8.0)
    axa_work_mon = fields.Boolean('Monday', default=True)
    axa_work_tue = fields.Boolean('Tuesday', default=True)
    axa_work_wed = fields.Boolean('Wednesday', default=True)
    axa_work_thu = fields.Boolean('Thursday', default=True)
    axa_work_fri = fields.Boolean('Friday', default=True)
    axa_work_sat = fields.Boolean('Saturday', default=False)
    axa_work_sun = fields.Boolean('Sunday', default=False)
    axa_refresh_seconds = fields.Integer('Dashboard Refresh (seconds)', default=60)
    axa_monthly_email = fields.Boolean('Send Monthly Summary Emails')
    axa_email_attach_pdf = fields.Boolean('Attach PDF to Summary Emails', default=True)

    @api.constrains('axa_late_grace', 'axa_early_grace', 'axa_default_start', 'axa_default_hours',
                    'axa_refresh_seconds')
    def _check_axa_settings(self):
        for company in self:
            if company.axa_late_grace < 0 or company.axa_early_grace < 0:
                raise ValidationError(_('Grace periods cannot be negative.'))
            if not 0 <= company.axa_default_start < 24:
                raise ValidationError(_('The default start time must be between 00:00 and 23:59.'))
            if not 0 < company.axa_default_hours <= 24 or company.axa_default_start + company.axa_default_hours > 24:
                raise ValidationError(_('The default working day must end before midnight.'))
            if company.axa_refresh_seconds and company.axa_refresh_seconds < 10:
                raise ValidationError(_('The dashboard refresh must be at least 10 seconds, or 0 to turn it off.'))

    def _axa_default_weekdays(self):
        self.ensure_one()
        flags = [self.axa_work_mon, self.axa_work_tue, self.axa_work_wed, self.axa_work_thu, self.axa_work_fri,
                 self.axa_work_sat, self.axa_work_sun]
        return {day for day, flag in enumerate(flags) if flag}
