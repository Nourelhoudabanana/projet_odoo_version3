from odoo import models, fields, api, _

class ClientBalance(models.Model):
    _name = 'client.balance'
    _description = 'Solde par client'
    _rec_name = 'client_name'

    client_id = fields.Many2one('res.partner', string="Client", required=True)
    client_name = fields.Char(string="Nom du client", compute="_compute_client_info", store=True)
    balance = fields.Float(string="Solde dû", compute="_compute_balance", store=True)
    overdue_amount = fields.Float(string="Montant en retard", compute="_compute_balance", store=True)
    last_payment_date = fields.Date(string="Dernier paiement", compute="_compute_balance", store=True)
    invoice_count = fields.Integer(string="Nb factures impayées", compute="_compute_balance", store=True)

    @api.depends('client_id')
    def _compute_client_info(self):
        for rec in self:
            rec.client_name = rec.client_id.name

    @api.depends('client_id')
    def _compute_balance(self):
        for rec in self:
            # Factures non payées
            invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', rec.client_id.id),
                ('payment_state', 'in', ['not_paid', 'partial'])
            ])
            
            rec.balance = sum(invoices.mapped('amount_residual'))
            rec.invoice_count = len(invoices)
            
            # Factures en retard
            today = fields.Date.today()
            overdue_invoices = invoices.filtered(lambda i: i.invoice_date_due and i.invoice_date_due < today)
            rec.overdue_amount = sum(overdue_invoices.mapped('amount_residual'))
            
            # Dernier paiement
            last_payment = self.env['encaissement.payment'].search([
                ('partner_id', '=', rec.client_id.id),
                ('state', '=', 'paid')
            ], order='date desc', limit=1)
            
            rec.last_payment_date = last_payment.date if last_payment else False
    
    @api.model
    def refresh_balances(self):
        """Rafraîchit tous les soldes clients"""
        self.search([]).unlink()
        
        clients = self.env['res.partner'].search([('is_company', '=', True)])
        for client in clients:
            self.create({'client_id': client.id})
        
        return True
    
    def action_view_invoices(self):
        """Affiche TOUTES les factures du client (payées ET non payées)"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Factures - {self.client_name}',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', self.client_id.id)
            ],
            'context': {
                'default_move_type': 'out_invoice',
                'search_default_partner_id': self.client_id.id,
            },
            'target': 'current',
        }