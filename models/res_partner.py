# -*- coding: utf-8 -*-

from odoo import models, fields, api, _


class ResPartner(models.Model):
    """Show customer receivable per salesperson - REQUIREMENT 6a"""
    _inherit = 'res.partner'
    
    my_total_due = fields.Monetary(
        'My Receivable',
        compute='_compute_my_total_due',
        currency_field='currency_id'
    )
    
    my_invoice_count = fields.Integer(
        'My Invoices',
        compute='_compute_my_invoice_count'
    )
    
    @api.depends_context('uid')
    def _compute_my_total_due(self):
        """Calculate receivable for current salesperson only"""
        for partner in self:
            lines = self.env['account.move.line'].search([
                ('partner_id', '=', partner.id),
                ('salesperson_id', '=', self.env.user.id),
                ('account_id.account_type', '=', 'asset_receivable'),
                ('reconciled', '=', False),
                ('parent_state', '=', 'posted')
            ])
            partner.my_total_due = sum(lines.mapped('amount_residual'))
    
    @api.depends_context('uid')
    def _compute_my_invoice_count(self):
        """Count my invoices for this customer"""
        for partner in self:
            partner.my_invoice_count = self.env['account.move'].search_count([
                ('partner_id', '=', partner.id),
                ('invoice_user_id', '=', self.env.user.id),
                ('move_type', 'in', ['out_invoice', 'out_refund'])
            ])
    
    def action_view_my_receivable(self):
        """View my receivable details"""
        self.ensure_one()
        return {
            'name': _('My Receivable: %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'account.move.line',
            'view_mode': 'tree',
            'domain': [
                ('partner_id', '=', self.id),
                ('salesperson_id', '=', self.env.user.id),
                ('account_id.account_type', '=', 'asset_receivable'),
                ('reconciled', '=', False)
            ],
            'context': {'create': False}
        }
    
    def action_view_my_invoices(self):
        """View my invoices for this customer"""
        self.ensure_one()
        return {
            'name': _('My Invoices: %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'tree,form',
            'domain': [
                ('partner_id', '=', self.id),
                ('invoice_user_id', '=', self.env.user.id),
                ('move_type', 'in', ['out_invoice', 'out_refund'])
            ],
            'context': {'create': False}
        }