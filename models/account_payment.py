from odoo import models

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def action_post(self):
        res = super().action_post()

        for payment in self:
            self.env['encaissement.payment'].create({
                'partner_id': payment.partner_id.id,
                'amount': payment.amount,
                'date': payment.date,
                'state': 'paid',
                'payment_method': 'bank',
                'name': payment.name,
            })

        return res