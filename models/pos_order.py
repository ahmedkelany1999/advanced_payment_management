# -*- coding: utf-8 -*-

from odoo import models


class PosOrder(models.Model):
    """Link POS user to invoice salesperson - REQUIREMENT 2"""
    _inherit = 'pos.order'

    def _prepare_invoice_vals(self):
        """Inject invoice_user_id from POS user"""
        vals = super()._prepare_invoice_vals()
        if self.user_id:
            vals['invoice_user_id'] = self.user_id.id
        return vals