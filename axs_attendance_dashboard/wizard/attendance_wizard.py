from datetime import datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from ..models.engine import UTC


class AttendanceAddWizard(models.TransientModel):
    _name = 'axa.attendance.wizard'
    _description = 'Add Attendance'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True, readonly=True)
    date = fields.Date('Date', required=True)
    check_in_time = fields.Float('Check In', required=True, help="In the employee's time zone.")
    with_check_out = fields.Boolean('Checked Out', default=True)
    check_out_time = fields.Float('Check Out', help="In the employee's time zone.")
    tz_name = fields.Char('Time Zone', compute='_compute_tz_name')

    @api.depends('employee_id')
    def _compute_tz_name(self):
        engine = self.env['axa.attendance.engine']
        for wizard in self:
            wizard.tz_name = str(engine._tz(wizard.employee_id.sudo())) if wizard.employee_id else False

    def _stamp(self, hours):
        tz = self.env['axa.attendance.engine']._tz(self.employee_id.sudo())
        local = datetime.combine(self.date, time.min, tz) + timedelta(hours=hours)
        return local.astimezone(UTC).replace(tzinfo=None)

    def action_create(self):
        self.ensure_one()
        engine = self.env['axa.attendance.engine']
        if not engine._check_employees(self.employee_id.ids):
            raise AccessError(_('You cannot add attendances for this employee.'))
        if not 0 <= self.check_in_time < 24 or (self.with_check_out and not 0 < self.check_out_time <= 24):
            raise UserError(_('Times must be between 00:00 and 24:00.'))
        values = {'employee_id': self.employee_id.id, 'check_in': self._stamp(self.check_in_time)}
        if self.with_check_out:
            if self.check_out_time <= self.check_in_time:
                raise UserError(_('The check-out must be after the check-in.'))
            values['check_out'] = self._stamp(self.check_out_time)
        # created with the user's own rights: Odoo's attendance rules apply
        self.env['hr.attendance'].create(values)
        return {'type': 'ir.actions.act_window_close'}
