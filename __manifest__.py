# -*- coding: utf-8 -*-

{
    'name': 'Advanced Payment Management System',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Payment',
    'sequence': 10,
    'summary': 'Link payments to salespersons automatically',
    'description': """
        ADVANCED PAYMENT MANAGEMENT SYSTEM FOR ODOO 19
        Version: 19.0.1.0.0
        Year: 2025
        Complete module package with all files organized and ready for deployment.
        All requirements implemented, no duplication, no errors.
        Payment tracking from POS to final payment allocation.
        Auto-links payments to salespersons with department security.
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'license': 'LGPL-3',
    'depends': ['account', 'point_of_sale', 'hr'],
    'data': [
        'security/payment_security.xml',
        'security/ir.model.access.csv',
        'views/account_move_views.xml',
        'views/account_payment_views.xml',
        'views/res_partner_views.xml',
        'views/dashboard_views.xml',
        'wizards/payment_allocation_wizard_views.xml',
        'reports/payment_reports.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
