# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from lxml import etree


class AccountMove(models.Model):
    """Track salesperson on invoices and propagate to lines - REQUIREMENT 1 & 6"""
    _inherit = 'account.move'

    invoice_user_id = fields.Many2one(
        'res.users', 'Salesperson',
        default=lambda self: self.env.user,
        tracking=True, index=True, copy=False
    )

    # related field — safe and stored for fast search/group_by
    department_id = fields.Many2one(
        'hr.department',
        string='Department',
        related='invoice_user_id.employee_id.department_id',
        store=True,
        readonly=True
    )
    
    payment_count = fields.Integer(compute='_compute_payment_count')

    def _compute_payment_count(self):
        """Count linked payments for smart button"""
        for rec in self:
            rec.payment_count = self.env['account.payment'].search_count([
                '|', ('reconciled_bill_ids', 'in', rec.id),
                     ('reconciled_invoice_ids', 'in', rec.id)
            ])

    @api.model_create_multi
    def create(self, vals_list):
        """Ensure invoice_user_id is set, then propagate to lines"""
        for vals in vals_list:
            if not vals.get('invoice_user_id'):
                vals['invoice_user_id'] = vals.get('user_id', self.env.user.id)
        
        invoices = super().create(vals_list)
        invoices._propagate_salesperson_to_lines()
        return invoices
    
    def write(self, vals):
        """Re-propagate salesperson if changed"""
        result = super().write(vals)
        if 'invoice_user_id' in vals:
            self._propagate_salesperson_to_lines()
        return result

    def _propagate_salesperson_to_lines(self):
        """Propagate invoice_user_id to all invoice lines"""
        for rec in self.filtered('invoice_user_id'):
            lines_to_update = rec.invoice_line_ids.filtered(
                lambda l: l.salesperson_id != rec.invoice_user_id
            )
            if lines_to_update:
                lines_to_update.write({'salesperson_id': rec.invoice_user_id.id})

    def action_view_payments(self):
        """Smart button: view linked payments"""
        self.ensure_one()
        return {
            'name': _('Payments'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'tree,form',
            'domain': [
                '|', ('reconciled_bill_ids', 'in', self.id),
                     ('reconciled_invoice_ids', 'in', self.id)
            ],
            'context': {'create': False}
        }

    # ---------------------------
    # fields_view_get override
    # ---------------------------
    @api.model
    def fields_view_get(self, view_id=None, view_type='form', toolbar=False, submenu=False):
        """
        Inject domain dynamically into "My Department" filter in the search view
        WITHOUT using placeholder in XML (prevents Access Rights errors).
        """
        res = super().fields_view_get(view_id=view_id, view_type=view_type, toolbar=toolbar, submenu=submenu)

        # Only modify search view of account.move
        if view_type == 'search' and self._name == 'account.move' and res.get('arch'):
            user = self.env.user
            dept = user.employee_id.department_id.id if user.employee_id else False

            # Parse the XML arch
            doc = etree.fromstring(res['arch'])

            # Inject domain into filter "my_department"
            for node in doc.xpath("//filter[@name='my_department']"):
                if dept:
                    node.set('domain', f"[('department_id', '=', {dept})]")
                else:
                    node.set('domain', "[('department_id', '=', False)]")

            # Convert back to string
            res['arch'] = etree.tostring(doc, encoding='unicode')

        return res
