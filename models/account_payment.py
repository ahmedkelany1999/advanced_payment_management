# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
import logging

_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    """Auto-compute salesperson from invoices - REQUIREMENT 1, 2, 5"""
    _inherit = 'account.payment'

    salesperson_id = fields.Many2one(
        'res.users', 'Salesperson',
        compute='_compute_salesperson', store=True,
        index='btree_not_null', copy=False
    )
    
    department_id = fields.Many2one(
        'hr.department', 'Department',
        compute='_compute_department', store=True, index=True
    )
    
    invoice_count = fields.Integer(compute='_compute_invoice_count')
    is_allocated = fields.Boolean(compute='_compute_is_allocated', store=True)

    @api.depends('reconciled_invoice_ids.invoice_user_id', 'reconciled_bill_ids.invoice_user_id')
    def _compute_salesperson(self):
        """Compute salesperson from first linked invoice"""
        for payment in self:
            invoices = payment.reconciled_invoice_ids | payment.reconciled_bill_ids
            payment.salesperson_id = invoices[0].invoice_user_id if invoices else False
    
    @api.depends('salesperson_id.employee_id.department_id')
    def _compute_department(self):
        """Compute department from salesperson"""
        for payment in self:
            payment.department_id = payment.salesperson_id.employee_id.department_id if \
                                    payment.salesperson_id and payment.salesperson_id.employee_id else False
    
    @api.depends('reconciled_invoice_ids', 'reconciled_bill_ids')
    def _compute_invoice_count(self):
        """Count linked invoices"""
        for payment in self:
            payment.invoice_count = len(payment.reconciled_invoice_ids | payment.reconciled_bill_ids)
    
    @api.depends('salesperson_id')
    def _compute_is_allocated(self):
        """Check if payment is allocated"""
        for payment in self:
            payment.is_allocated = bool(payment.salesperson_id)

    @api.constrains('salesperson_id', 'reconciled_invoice_ids', 'reconciled_bill_ids')
    def _check_salesperson_consistency(self):
        """Ensure all linked invoices have same salesperson"""
        for payment in self.filtered('salesperson_id'):
            invoices = payment.reconciled_invoice_ids | payment.reconciled_bill_ids
            if not invoices:
                continue
            
            salespersons = invoices.mapped('invoice_user_id').filtered(lambda s: s)
            if len(set(salespersons.ids)) > 1:
                raise ValidationError(_(
                    'Payment linked to multiple salespersons: %s\n'
                    'Payment can only link to ONE salesperson.'
                ) % ', '.join(salespersons.mapped('name')))
            
            if salespersons and payment.salesperson_id not in salespersons:
                raise ValidationError(_(
                    'Payment salesperson (%s) does not match invoice salesperson (%s)'
                ) % (payment.salesperson_id.name, salespersons[0].name))

    def _synchronize_to_moves(self, changed_fields):
        """Propagate salesperson to journal entry lines"""
        result = super()._synchronize_to_moves(changed_fields)
        for payment in self.filtered(lambda p: p.salesperson_id and p.move_id):
            payment.move_id.line_ids.filtered(lambda l: not l.salesperson_id).salesperson_id = payment.salesperson_id
        return result
    
    def action_post(self):
        """Execute auto-reconciliation after posting"""
        result = super().action_post()
        for payment in self:
            try:
                payment._reconcile_with_invoices()
                _logger.info(f'Reconciled payment {payment.name}')
            except Exception as e:
                _logger.warning(f'Reconciliation failed for {payment.name}: {e}')
        return result

    def _reconcile_with_invoices(self):
        """Auto-reconcile payment with invoices - REQUIREMENT 2"""
        self.ensure_one()
        invoices = self.reconciled_invoice_ids | self.reconciled_bill_ids
        if not invoices:
            return
        
        payment_lines = self.line_ids.filtered(
            lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable') and not l.reconciled
        )
        invoice_lines = invoices.line_ids.filtered(
            lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable') and not l.reconciled
        )
        
        if payment_lines and invoice_lines:
            (payment_lines + invoice_lines).reconcile()
    
    def action_view_invoices(self):
        """Smart button: view linked invoices"""
        self.ensure_one()
        return {
            'name': _('Invoices'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', (self.reconciled_invoice_ids | self.reconciled_bill_ids).ids)],
            'context': {'create': False}
        }
    
    def action_allocate_to_salesperson(self):
        """Manual allocation button - REQUIREMENT 5"""
        self.ensure_one()
        
        if self.is_allocated:
            raise UserError(_('Already allocated to %s') % self.salesperson_id.name)
        if self.state != 'posted':
            raise UserError(_('Only posted payments can be allocated'))
        
        invoices = self.reconciled_invoice_ids | self.reconciled_bill_ids
        if not invoices:
            raise UserError(_('Payment must be linked to invoices'))
        
        # Check permission
        if not invoices.filtered(lambda inv: inv.invoice_user_id == self.env.user):
            raise UserError(_('You can only allocate your own invoices'))
        
        self._compute_salesperson()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('✅ Success'),
                'message': _('Allocated to %s') % self.salesperson_id.name,
                'type': 'success'
            }
        }
    
    def action_bulk_allocate_unallocated(self):
        """Bulk allocation for multiple payments - REQUIREMENT 5"""
        unallocated = self.filtered(lambda p: not p.is_allocated and p.state == 'posted')
        if not unallocated:
            raise UserError(_('No unallocated payments found'))
        
        success = failed = 0
        failed_list = []
        
        for payment in unallocated:
            try:
                payment._compute_salesperson()
                success += 1 if payment.salesperson_id else 0
                if not payment.salesperson_id:
                    failed += 1
                    failed_list.append(payment.name)
            except:
                failed += 1
                failed_list.append(payment.name)
        
        message = _('✅ Allocated: %d | ❌ Failed: %d') % (success, failed)
        if failed_list:
            message += '\n' + ', '.join(failed_list[:5])
            if len(failed_list) > 5:
                message += _(' +%d more') % (len(failed_list) - 5)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Bulk Allocation'),
                'message': message,
                'type': 'success' if success > 0 else 'warning',
                'sticky': True
            }
        }

    # ---------------------------
    # FIX: Dynamic Department Filter (Odoo 19 Compatible)
    # ---------------------------
    @api.model
    def fields_view_get(self, view_id=None, view_type='form', toolbar=False, submenu=False):
        """
        Dynamically inject domain into "My Department" filter
        without using placeholder to avoid Access Rights errors.
        """
        res = super().fields_view_get(view_id=view_id, view_type=view_type, toolbar=toolbar, submenu=submenu)

        # Apply only to search view of account.payment
        if view_type == 'search' and self._name == 'account.payment' and res.get('arch'):
            user = self.env.user
            dept = user.employee_id.department_id.id if user.employee_id else False

            # Parse XML arch
            doc = etree.fromstring(res['arch'])

            # Inject domain into my_department filter
            for node in doc.xpath("//filter[@name='my_department']"):
                if dept:
                    node.set('domain', f"[('department_id', '=', {dept})]")
                else:
                    node.set('domain', "[('department_id', '=', False)]")

            # Convert back to string
            res['arch'] = etree.tostring(doc, encoding='unicode')

        return res