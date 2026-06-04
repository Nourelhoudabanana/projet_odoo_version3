from odoo import models, fields, api, _

class ClientSales(models.Model):
    _name = 'client.sales'
    _description = 'Ventes par client'
    _rec_name = 'client_name'
    _order = 'total_achats_ttc desc'

    client_id = fields.Many2one('res.partner', string="Client", required=True)
    client_name = fields.Char(string="Client", related='client_id.name', store=True)
    
    # Champs pour les statistiques
    total_achats_ttc = fields.Monetary(string="Total TTC", compute="_compute_stats", store=True)
    total_achats_ht = fields.Monetary(string="Total HT", compute="_compute_stats", store=True)
    total_paye = fields.Monetary(string="Total payé", compute="_compute_stats", store=True)
    reste_a_payer = fields.Monetary(string="Reste à payer", compute="_compute_stats", store=True)
    nombre_factures = fields.Integer(string="Nombre factures", compute="_compute_stats", store=True)
    nombre_factures_payees = fields.Integer(string="Factures payées", compute="_compute_stats", store=True)
    nombre_factures_impayees = fields.Integer(string="Factures impayées", compute="_compute_stats", store=True)
    derniere_facture_date = fields.Date(string="Dernière facture", compute="_compute_stats", store=True)
    premier_achat_date = fields.Date(string="Premier achat", compute="_compute_stats", store=True)
    
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

    @api.depends('client_id')
    def _compute_stats(self):
        for rec in self:
            if not rec.client_id:
                continue
            
            # Factures du client
            invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', rec.client_id.id),
                ('state', '=', 'posted')
            ])
            
            rec.nombre_factures = len(invoices)
            rec.total_achats_ttc = sum(invoices.mapped('amount_total'))
            rec.total_achats_ht = sum(invoices.mapped('amount_untaxed'))
            
            total_residual = sum(invoices.mapped('amount_residual'))
            rec.reste_a_payer = total_residual
            rec.total_paye = rec.total_achats_ttc - total_residual
            
            # Compter factures payées vs impayées
            paid = invoices.filtered(lambda i: i.amount_residual <= 0)
            unpaid = invoices.filtered(lambda i: i.amount_residual > 0)
            rec.nombre_factures_payees = len(paid)
            rec.nombre_factures_impayees = len(unpaid)
            
            # Dates
            if invoices:
                dates = invoices.mapped('invoice_date')
                rec.derniere_facture_date = max(dates) if dates else False
                rec.premier_achat_date = min(dates) if dates else False

    @api.model
    def refresh_stats(self):
        """Rafraîchir les statistiques"""
        self.search([]).unlink()
        
        # Récupérer tous les clients avec des factures
        self.env.cr.execute("""
            SELECT DISTINCT partner_id 
            FROM account_move 
            WHERE move_type = 'out_invoice' 
            AND state = 'posted'
            AND partner_id IS NOT NULL
        """)
        
        for row in self.env.cr.fetchall():
            if row[0]:
                self.create({'client_id': row[0]})
        
        return True
    
    def action_view_client_invoices(self):
        """Voir toutes les factures du client"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Factures - {self.client_name}',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', self.client_id.id),
                ('state', '=', 'posted')
            ],
            'target': 'current',
        }
    
    def action_view_paid_invoices(self):
        """Voir les factures payées"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Factures payées - {self.client_name}',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', self.client_id.id),
                ('amount_residual', '=', 0),
                ('state', '=', 'posted')
            ],
            'target': 'current',
        }
    
    def action_view_unpaid_invoices(self):
        """Voir les factures impayées"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'Factures impayées - {self.client_name}',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', self.client_id.id),
                ('amount_residual', '>', 0),
                ('state', '=', 'posted')
            ],
            'target': 'current',
        }