# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class AccountMoveLine(models.Model):
    """Track salesperson and prevent cross-salesperson reconciliation - REQ 3 & 5"""
    _inherit = 'account.move.line'

    salesperson_id = fields.Many2one(
        'res.users', 'Salesperson',
        index=True, tracking=True, copy=False
    )
    
    department_id = fields.Many2one(
        'hr.department', 'Department',
        compute='_compute_department', store=True, index=True
    )

    @api.depends('salesperson_id.employee_id.department_id')
    def _compute_department(self):
        """Auto-compute department from salesperson"""
        for line in self:
            line.department_id = line.salesperson_id.employee_id.department_id if \
                                 line.salesperson_id and line.salesperson_id.employee_id else False

    @api.model_create_multi
    def create(self, vals_list):
        """Auto-assign salesperson from parent invoice"""
        for vals in vals_list:
            if not vals.get('salesperson_id') and vals.get('move_id'):
                move = self.env['account.move'].browse(vals['move_id'])
                if move.invoice_user_id:
                    vals['salesperson_id'] = move.invoice_user_id.id
        return super().create(vals_list)

    def reconcile(self):
        """Override: validate then reconcile then link payments"""
        self._validate_before_reconcile()
        result = super().reconcile()
        self._link_payments_to_salesperson()
        return result
    
    def _validate_before_reconcile(self):
        """Validate reconciliation rules - REQUIREMENT 5"""
        for line in self.filtered(lambda l: not l.reconciled):
            
            # Check account is reconcilable
            if not line.account_id.reconcile:
                raise UserError(_(
                    'Account "%s" is not configured for reconciliation.\n'
                    'Enable "Allow Reconciliation" in Chart of Accounts.'
                ) % line.account_id.display_name)
            
            # Check line has amount
            if not line.debit and not line.credit:
                raise UserError(_('Cannot reconcile line with zero amount'))
            
            # Check salesperson consistency - CRITICAL
            if line.salesperson_id:
                conflicting = (self - line).filtered(
                    lambda l: l.salesperson_id and l.salesperson_id != line.salesperson_id
                )
                
                if conflicting:
                    raise UserError(_(
                        '❌ RECONCILIATION BLOCKED\n\n'
                        'Cannot mix salespersons:\n'
                        '  Current: %s (%s)\n'
                        '  Conflicts: %s\n\n'
                        'Each salesperson can only reconcile their own transactions.'
                    ) % (
                        line.salesperson_id.name, line.move_id.name,
                        ', '.join(['%s (%s)' % (l.salesperson_id.name, l.move_id.name) 
                                   for l in conflicting[:3]])
                    ))
    
    def _link_payments_to_salesperson(self):
        """Auto-link payment lines to salesperson after reconciliation"""
        for line in self.filtered('salesperson_id'):
            payment_lines = self._get_payment_lines_from_reconciliation()
            payment_lines.filtered(lambda l: not l.salesperson_id).salesperson_id = line.salesperson_id
    
    def _get_payment_lines_from_reconciliation(self):
        """Extract payment lines from reconciliation matches"""
        self.ensure_one()
        payment_lines = self.env['account.move.line']
        
        for match in self.matched_debit_ids:
            payment_lines |= match.debit_move_id
        for match in self.matched_credit_ids:
            payment_lines |= match.credit_move_id
            
        return payment_lines.filtered('payment_id')