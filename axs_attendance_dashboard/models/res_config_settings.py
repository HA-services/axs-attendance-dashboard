from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    axa_late_grace = fields.Integer(related='company_id.axa_late_grace', readonly=False)
    axa_early_grace = fields.Integer(related='company_id.axa_early_grace', readonly=False)
    axa_default_start = fields.Float(related='company_id.axa_default_start', readonly=False)
    axa_default_hours = fields.Float(related='company_id.axa_default_hours', readonly=False)
    axa_work_mon = fields.Boolean(related='company_id.axa_work_mon', readonly=False)
    axa_work_tue = fields.Boolean(related='company_id.axa_work_tue', readonly=False)
    axa_work_wed = fields.Boolean(related='company_id.axa_work_wed', readonly=False)
    axa_work_thu = fields.Boolean(related='company_id.axa_work_thu', readonly=False)
    axa_work_fri = fields.Boolean(related='company_id.axa_work_fri', readonly=False)
    axa_work_sat = fields.Boolean(related='company_id.axa_work_sat', readonly=False)
    axa_work_sun = fields.Boolean(related='company_id.axa_work_sun', readonly=False)
    axa_refresh_seconds = fields.Integer(related='company_id.axa_refresh_seconds', readonly=False)
    axa_monthly_email = fields.Boolean(related='company_id.axa_monthly_email', readonly=False)
    axa_email_attach_pdf = fields.Boolean(related='company_id.axa_email_attach_pdf', readonly=False)
