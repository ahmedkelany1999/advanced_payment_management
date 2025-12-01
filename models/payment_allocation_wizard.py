# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PaymentAllocationWizard(models.TransientModel):
    """Interactive wizard for bulk payment allocation - REQUIREMENT 5"""
    _name = 'payment.allocation.wizard'
    _description = 'Payment Allocation Wizard'

    allocation_type = fields.Selection([
        ('auto', 'Auto-allocate from Invoices'),
        ('manual', 'Manually Select Salesperson')
    ], default='auto', required=True)
    
    salesperson_id = fields.Many2one('res.users', domain=[('share', '=', False)])
    
    payment_ids = fields.Many2many(
        'account.payment',
        domain=[('is_allocated', '=', False), ('state', '=', 'posted')]
    )
    
    unallocated_count = fields.Integer(compute='_compute_unallocated_count')

    @api.depends('payment_ids')
    def _compute_unallocated_count(self):
        """Count unallocated payments"""
        for wizard in self:
            wizard.unallocated_count = len(wizard.payment_ids)
    
    @api.model
    def default_get(self, fields_list):
        """Load unallocated payments"""
        res = super().default_get(fields_list)
        
        # Scenario 1: Called from selection
        active_ids = self.env.context.get('active_ids', [])
        if active_ids:
            unallocated = self.env['account.payment'].browse(active_ids).filtered(
                lambda p: not p.is_allocated and p.state == 'posted'
            )
        # Scenario 2: Called from menu
        else:
            unallocated = self.env['account.payment'].search([
                ('is_allocated', '=', False),
                ('state', '=', 'posted')
            ], limit=100, order='date desc')
        
        res['payment_ids'] = [(6, 0, unallocated.ids)]
        return res
    
    def action_allocate(self):
        """Execute allocation"""
        self.ensure_one()
        
        if not self.payment_ids:
            raise UserError(_('No payments selected'))
        if self.allocation_type == 'manual' and not self.salesperson_id:
            raise UserError(_('Select salesperson for manual allocation'))
        
        success = failed = 0
        failed_list = []
        
        for payment in self.payment_ids:
            try:
                if self.allocation_type == 'manual':
                    payment.salesperson_id = self.salesperson_id
                    success += 1
                else:
                    payment._compute_salesperson()
                    if payment.salesperson_id:
                        success += 1
                    else:
                        failed += 1
                        failed_list.append(payment.name)
            except:
                failed += 1
                failed_list.append(payment.name)
        
        message = _('✅ Allocated: %d | ❌ Failed: %d') % (success, failed)
        if failed_list:
            message += '\n' + '\n'.join(failed_list[:10])
            if len(failed_list) > 10:
                message += _('\n... +%d more') % (len(failed_list) - 10)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Allocation Complete'),
                'message': message,
                'type': 'success' if success > 0 else 'warning',
                'sticky': True
            }
        }