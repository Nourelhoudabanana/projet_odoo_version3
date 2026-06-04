from odoo import models, fields, api, _
from datetime import date, datetime, timedelta
from collections import defaultdict

class FinanceDashboard(models.Model):
    _name = 'finance.dashboard'
    _description = 'Tableau de Bord Financier Direction'
    _rec_name = 'name'

    name = fields.Char(default="Tableau de Bord Financier", readonly=True)
    
    # CHAMP AJOUTÉ POUR LA STABILITÉ DE LA VUE
    state = fields.Selection([
        ('dashboard', 'Dashboard')
    ], default='dashboard', invisible=True)
    
    # ========== INDICATEURS CLÉS (KPIs) ==========
    total_encaissements = fields.Float(compute='_compute_kpis', string="Total Encaissements")
    encaissements_mois = fields.Float(compute='_compute_kpis', string="Encaissements du Mois")
    encaissements_jour = fields.Float(compute='_compute_kpis', string="Encaissements du Jour")
    nb_encaissements = fields.Integer(compute='_compute_kpis', string="Nombre d'encaissements")
    
    total_decaissements = fields.Float(compute='_compute_kpis', string="Total Décaissements")
    decaissements_mois = fields.Float(compute='_compute_kpis', string="Décaissements du Mois")
    nb_decaissements = fields.Integer(compute='_compute_kpis', string="Nombre de décaissements")
    
    tresorerie_nette = fields.Float(compute='_compute_kpis', string="Trésorerie Nette")
    tresorerie_previsionnelle = fields.Float(compute='_compute_kpis', string="Trésorerie Prévisionnelle")
    
    total_creances = fields.Float(compute='_compute_kpis', string="Créances Clients")
    creances_retard = fields.Float(compute='_compute_kpis', string="Créances en Retard")
    nb_factures_impayees = fields.Integer(compute='_compute_kpis', string="Factures Impayées")
    nb_factures_payees = fields.Integer(compute='_compute_kpis', string="Factures Payées")
    
    taux_recouvrement = fields.Float(compute='_compute_kpis', string="Taux de Recouvrement (%)")
    taux_retard = fields.Float(compute='_compute_kpis', string="Taux de Créances en Retard (%)")
    
    sante_financiere = fields.Selection([
        ('excellent', 'Excellent'),
        ('bon', 'Bon'),
        ('attention', 'Attention'),
        ('critique', 'Critique'),
    ], compute='_compute_kpis', string="Santé Financière")
    
    # ========== DONNÉES POUR GRAPHIQUES ==========
    encaissements_mensuels_ids = fields.One2many('dashboard.encaissements.mensuels', 'dashboard_id', string="Encaissements mensuels")
    repartition_paiements_ids = fields.One2many('dashboard.repartition.paiements', 'dashboard_id', string="Répartition par mode")
    top_clients_ids = fields.One2many('dashboard.top.clients', 'dashboard_id', string="Top Clients")
    evolution_tresorerie_ids = fields.One2many('dashboard.evolution.tresorerie', 'dashboard_id', string="Évolution trésorerie")
    alertes_ids = fields.One2many('dashboard.alertes', 'dashboard_id', string="Alertes")
    
    @api.depends()
    def _compute_kpis(self):
        for rec in self:
            today = date.today()
            first_day_month = today.replace(day=1)
            
            encaissements = self.env['encaissement.payment'].search([('state', '=', 'paid')])
            encaissements_mois = self.env['encaissement.payment'].search([
                ('state', '=', 'paid'),
                ('date', '>=', first_day_month)
            ])
            encaissements_jour = self.env['encaissement.payment'].search([
                ('state', '=', 'paid'),
                ('date', '=', today)
            ])
            
            rec.total_encaissements = sum(encaissements.mapped('amount'))
            rec.encaissements_mois = sum(encaissements_mois.mapped('amount'))
            rec.encaissements_jour = sum(encaissements_jour.mapped('amount'))
            rec.nb_encaissements = len(encaissements)
            
            decaissements = self.env['supplier.payment'].search([('state', '=', 'paid')])
            decaissements_mois = self.env['supplier.payment'].search([
                ('state', '=', 'paid'),
                ('date', '>=', first_day_month)
            ])
            
            rec.total_decaissements = sum(decaissements.mapped('amount'))
            rec.decaissements_mois = sum(decaissements_mois.mapped('amount'))
            rec.nb_decaissements = len(decaissements)
            
            rec.tresorerie_nette = rec.total_encaissements - rec.total_decaissements
            
            factures_non_payees = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('payment_state', 'in', ['not_paid', 'partial'])
            ])
            rec.total_creances = sum(factures_non_payees.mapped('amount_residual'))
            
            factures_retard = factures_non_payees.filtered(
                lambda i: i.invoice_date_due and i.invoice_date_due < today
            )
            rec.creances_retard = sum(factures_retard.mapped('amount_residual'))
            rec.nb_factures_impayees = len(factures_non_payees)
            
            factures_payees = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('payment_state', '=', 'paid')
            ])
            rec.nb_factures_payees = len(factures_payees)
            
            total_factures = len(factures_non_payees) + len(factures_payees)
            if total_factures > 0:
                rec.taux_recouvrement = (rec.nb_factures_payees / total_factures) * 100
            else:
                rec.taux_recouvrement = 100
            
            if rec.total_creances > 0:
                rec.taux_retard = (rec.creances_retard / rec.total_creances) * 100
            else:
                rec.taux_retard = 0
            
            if rec.taux_recouvrement >= 90 and rec.tresorerie_nette > 0:
                rec.sante_financiere = 'excellent'
            elif rec.taux_recouvrement >= 75 and rec.tresorerie_nette > 0:
                rec.sante_financiere = 'bon'
            elif rec.taux_recouvrement >= 50:
                rec.sante_financiere = 'attention'
            else:
                rec.sante_financiere = 'critique'
            
            # Mettre à jour les graphiques
            rec._compute_graph_data()
    
    def _compute_graph_data(self):
        for rec in self:
            today = date.today()
            
            rec.encaissements_mensuels_ids.unlink()
            for i in range(11, -1, -1):
                mois = today.replace(day=1) - timedelta(days=i*30)
                mois_suivant = (mois.replace(day=28) + timedelta(days=4)).replace(day=1)
                
                encaissements_mois = self.env['encaissement.payment'].search([
                    ('state', '=', 'paid'),
                    ('date', '>=', mois),
                    ('date', '<', mois_suivant)
                ])
                total = sum(encaissements_mois.mapped('amount'))
                
                self.env['dashboard.encaissements.mensuels'].create({
                    'dashboard_id': rec.id,
                    'mois': mois.strftime('%b %Y'),
                    'montant': total,
                })
            
            rec.repartition_paiements_ids.unlink()
            modes = {
                'cash': 'Espèces',
                'check': 'Chèque',
                'bank': 'Virement'
            }
            for mode, label in modes.items():
                encaissements = self.env['encaissement.payment'].search([
                    ('state', '=', 'paid'),
                    ('payment_method', '=', mode)
                ])
                total = sum(encaissements.mapped('amount'))
                self.env['dashboard.repartition.paiements'].create({
                    'dashboard_id': rec.id,
                    'mode': label,
                    'montant': total,
                })
            
            rec.top_clients_ids.unlink()
            clients_data = {}
            encaissements = self.env['encaissement.payment'].search([('state', '=', 'paid')])
            for enc in encaissements:
                client_name = enc.partner_id.name
                if client_name:
                    clients_data[client_name] = clients_data.get(client_name, 0) + enc.amount
            
            top_clients = sorted(clients_data.items(), key=lambda x: x[1], reverse=True)[:5]
            for client_name, montant in top_clients:
                self.env['dashboard.top.clients'].create({
                    'dashboard_id': rec.id,
                    'client_name': client_name,
                    'montant': montant,
                })
            
            rec.evolution_tresorerie_ids.unlink()
            running_balance = 0
            transactions = []
            
            for enc in self.env['encaissement.payment'].search([('state', '=', 'paid')]):
                transactions.append(('income', enc.date, enc.amount))
            for dec in self.env['supplier.payment'].search([('state', '=', 'paid')]):
                transactions.append(('expense', dec.date, dec.amount))
            
            transactions.sort(key=lambda x: x[1])
            
            for trans in transactions[-30:]:
                if trans[0] == 'income':
                    running_balance += trans[2]
                else:
                    running_balance -= trans[2]
                
                self.env['dashboard.evolution.tresorerie'].create({
                    'dashboard_id': rec.id,
                    'date': trans[1].strftime('%d/%m') if trans[1] else '',
                    'solde': running_balance,
                })
            
            rec.alertes_ids.unlink()
            factures_retard = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('invoice_date_due', '<', today),
                ('payment_state', 'in', ['not_paid', 'partial'])
            ])
            for facture in factures_retard[:5]:
                jours_retard = (today - facture.invoice_date_due).days
                self.env['dashboard.alertes'].create({
                    'dashboard_id': rec.id,
                    'type': 'retard',
                    'message': f"Facture {facture.name} - Client: {facture.partner_id.name} - Retard: {jours_retard} jours - Montant: {facture.amount_residual:,.2f} €",
                    'niveau': 'danger' if jours_retard > 30 else 'warning',
                })
    
    def action_refresh(self):
        self._compute_kpis()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
    
    def action_view_encaissements(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Tous les encaissements',
            'res_model': 'encaissement.payment',
            'view_mode': 'list,form',
            'target': 'current',
        }
    
    def action_view_decaissements(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Tous les décaissements',
            'res_model': 'supplier.payment',
            'view_mode': 'list,form',
            'target': 'current',
        }
    
    def action_view_factures_impayees(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Factures impayées',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('move_type', '=', 'out_invoice'), ('payment_state', 'in', ['not_paid', 'partial'])],
            'target': 'current',
        }


# ========== MODÈLES POUR LES GRAPHIQUES ==========

class DashboardEncaissementsMensuels(models.Model):
    _name = 'dashboard.encaissements.mensuels'
    _description = 'Encaissements mensuels pour graphique'
    
    dashboard_id = fields.Many2one('finance.dashboard')
    mois = fields.Char(string="Mois")
    montant = fields.Float(string="Montant")


class DashboardRepartitionPaiements(models.Model):
    _name = 'dashboard.repartition.paiements'
    _description = 'Répartition des paiements'
    
    dashboard_id = fields.Many2one('finance.dashboard')
    mode = fields.Char(string="Mode")
    montant = fields.Float(string="Montant")


class DashboardTopClients(models.Model):
    _name = 'dashboard.top.clients'
    _description = 'Top clients'
    
    dashboard_id = fields.Many2one('finance.dashboard')
    client_name = fields.Char(string="Client")
    montant = fields.Float(string="Montant")


class DashboardEvolutionTresorerie(models.Model):
    _name = 'dashboard.evolution.tresorerie'
    _description = 'Évolution de la trésorerie'
    
    dashboard_id = fields.Many2one('finance.dashboard')
    date = fields.Char(string="Date")
    solde = fields.Float(string="Solde")


class DashboardAlertes(models.Model):
    _name = 'dashboard.alertes'
    _description = 'Alertes du dashboard'
    
    dashboard_id = fields.Many2one('finance.dashboard')
    type = fields.Char(string="Type")
    message = fields.Text(string="Message")
    niveau = fields.Selection([
        ('info', 'Info'),
        ('warning', 'Attention'),
        ('danger', 'Critique'),
    ], string="Niveau")