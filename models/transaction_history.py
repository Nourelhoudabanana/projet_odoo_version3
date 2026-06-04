from odoo import models, fields, api, _
from datetime import date

class TransactionHistory(models.Model):
    _name = 'transaction.history'
    _description = 'Historique des transactions'
    _order = 'date desc'
    _rec_name = 'reference'

    date = fields.Date(string="Date", required=True)
    type = fields.Selection([
        ('encaissement', 'Encaissement'),
        ('decaissement', 'Décaissement'),
    ], string="Type", required=True)
    reference = fields.Char(string="Référence", required=True)
    partner_id = fields.Many2one('res.partner', string="Client/Fournisseur")
    amount = fields.Float(string="Montant", required=True)
    payment_method = fields.Selection([
        ('cash', 'Espèces'),
        ('check', 'Chèque'),
        ('bank', 'Virement'),
    ], string="Mode de paiement")
    invoice_ref = fields.Char(string="Facture")
    user_id = fields.Many2one('res.users', string="Créé par")
    state = fields.Char(string="État")
    payment_id = fields.Integer(string="ID Paiement source")

    @api.model
    def refresh_history(self):
        """Rafraîchit l'historique depuis les paiements existants"""
        try:
            # Supprimer l'ancien historique
            self.search([]).unlink()
            
            # Ajouter les encaissements
            encaissements = self.env['encaissement.payment'].search([('state', 'in', ['confirmed', 'paid'])])
            for enc in encaissements:
                # Récupérer les noms des factures en filtrant les valeurs vides
                invoice_names = []
                for inv in enc.invoice_ids:
                    if inv.name and isinstance(inv.name, str):
                        invoice_names.append(inv.name)
                    elif inv.display_name and isinstance(inv.display_name, str):
                        invoice_names.append(inv.display_name)
                
                invoice_ref = ', '.join(invoice_names) if invoice_names else ''
                
                self.create({
                    'date': enc.date,
                    'type': 'encaissement',
                    'reference': enc.reference or '',
                    'partner_id': enc.partner_id.id if enc.partner_id else False,
                    'amount': enc.amount,
                    'payment_method': enc.payment_method,
                    'invoice_ref': invoice_ref,
                    'user_id': enc.create_uid.id if enc.create_uid else False,
                    'state': enc.state,
                    'payment_id': enc.id,
                })
            
            # Ajouter les décaissements
            decaissements = self.env['supplier.payment'].search([('state', 'in', ['confirmed', 'paid'])])
            for dec in decaissements:
                invoice_ref = ''
                if dec.invoice_id:
                    if dec.invoice_id.name and isinstance(dec.invoice_id.name, str):
                        invoice_ref = dec.invoice_id.name
                    elif dec.invoice_id.display_name and isinstance(dec.invoice_id.display_name, str):
                        invoice_ref = dec.invoice_id.display_name
                
                self.create({
                    'date': dec.date,
                    'type': 'decaissement',
                    'reference': dec.reference or '',
                    'partner_id': dec.partner_id.id if dec.partner_id else False,
                    'amount': dec.amount,
                    'payment_method': dec.payment_method,
                    'invoice_ref': invoice_ref,
                    'user_id': dec.create_uid.id if dec.create_uid else False,
                    'state': dec.state,
                    'payment_id': dec.id,
                })
            
            return True
        except Exception as e:
            _logger = logging.getLogger(__name__)
            _logger.error(f"Erreur dans refresh_history: {e}")
            return False
    
    def action_view_source(self):
        """Voir le paiement source"""
        if self.type == 'encaissement':
            return {
                'type': 'ir.actions.act_window',
                'name': 'Encaissement',
                'res_model': 'encaissement.payment',
                'res_id': self.payment_id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Décaissement',
                'res_model': 'supplier.payment',
                'res_id': self.payment_id,
                'view_mode': 'form',
                'target': 'current',
            }


# Ajouter l'import logging en haut du fichier
import logging

_logger = logging.getLogger(__name__)


class EncaissementPayment(models.Model):
    _inherit = 'encaissement.payment'
    
    def write(self, vals):
        """Mettre à jour l'historique automatiquement après modification"""
        result = super(EncaissementPayment, self).write(vals)
        if vals.get('state') or vals.get('amount'):
            try:
                self.env['transaction.history'].refresh_history()
            except Exception as e:
                _logger.error(f"Erreur mise à jour historique: {e}")
        return result
    
    def create(self, vals):
        """Mettre à jour l'historique automatiquement après création"""
        result = super(EncaissementPayment, self).create(vals)
        try:
            self.env['transaction.history'].refresh_history()
        except Exception as e:
            _logger.error(f"Erreur mise à jour historique: {e}")
        return result


class SupplierPayment(models.Model):
    _inherit = 'supplier.payment'
    
    def write(self, vals):
        """Mettre à jour l'historique automatiquement après modification"""
        result = super(SupplierPayment, self).write(vals)
        if vals.get('state') or vals.get('amount'):
            try:
                self.env['transaction.history'].refresh_history()
            except Exception as e:
                _logger.error(f"Erreur mise à jour historique: {e}")
        return result
    
    def create(self, vals):
        """Mettre à jour l'historique automatiquement après création"""
        result = super(SupplierPayment, self).create(vals)
        try:
            self.env['transaction.history'].refresh_history()
        except Exception as e:
            _logger.error(f"Erreur mise à jour historique: {e}")
        return result