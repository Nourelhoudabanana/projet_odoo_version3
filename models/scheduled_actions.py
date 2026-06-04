from odoo import models, fields, api, _
from datetime import date, timedelta
import logging

_logger = logging.getLogger(__name__)

class ScheduledActions(models.Model):
    _name = 'scheduled.actions'
    _description = 'Actions automatisées'
    _transient = True

    @api.model
    def check_overdue_invoices_daily(self):
        """Vérification quotidienne des factures en retard"""
        _logger.info("=== Vérification automatique des factures en retard ===")
        
        today = date.today()
        
        # Factures en retard
        overdue_invoices = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('is_late', '=', True),
            ('remaining_amount', '>', 0)
        ])
        
        alerts_created = 0
        for invoice in overdue_invoices:
            # Vérifier si une alerte existe déjà pour cette facture (dans les 7 derniers jours)
            existing = self.env['payment.alert'].search([
                ('invoice_id', '=', invoice.id),
                ('state', 'in', ['new', 'read']),
                ('date', '>=', today - timedelta(days=7))
            ], limit=1)
            
            if not existing:
                days_late = (today - invoice.invoice_date_due).days
                self.env['payment.alert'].create({
                    'title': f'Facture en retard - {invoice.name}',
                    'description': f'La facture {invoice.name} est en retard de {days_late} jours. Montant dû : {invoice.remaining_amount:.2f} €',
                    'invoice_id': invoice.id,
                    'partner_id': invoice.partner_id.id,
                    'amount_due': invoice.remaining_amount,
                    'alert_type': 'overdue' if days_late <= 15 else 'warning' if days_late <= 30 else 'overdue',
                })
                alerts_created += 1
                
                # Envoyer un rappel par email pour les retards > 15 jours
                if days_late > 15:
                    try:
                        invoice.action_send_reminder_email()
                    except Exception as e:
                        _logger.warning(f"Erreur envoi email: {e}")
        
        _logger.info(f"✅ Création de {alerts_created} alertes pour factures en retard")
        return alerts_created
    
    @api.model
    def send_payment_reminders_weekly(self):
        """Envoi de rappels hebdomadaires"""
        _logger.info("=== Envoi des rappels de paiement hebdomadaires ===")
        
        today = date.today()
        # Factures qui seront dues dans 7 jours
        soon_due = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('payment_state_display', 'in', ['not_paid', 'partial']),
            ('invoice_date_due', '=', today + timedelta(days=7)),
            ('remaining_amount', '>', 0)
        ])
        
        reminders_sent = 0
        for invoice in soon_due:
            # Vérifier si un rappel a déjà été envoyé récemment
            existing = self.env['payment.alert'].search([
                ('invoice_id', '=', invoice.id),
                ('alert_type', '=', 'reminder'),
                ('date', '>=', today - timedelta(days=30))
            ], limit=1)
            
            if not existing:
                self.env['payment.alert'].create({
                    'title': f'Rappel - Échéance proche - {invoice.name}',
                    'description': f'La facture {invoice.name} arrive à échéance le {invoice.invoice_date_due}. Montant restant : {invoice.remaining_amount:.2f} €',
                    'invoice_id': invoice.id,
                    'partner_id': invoice.partner_id.id,
                    'amount_due': invoice.remaining_amount,
                    'alert_type': 'reminder',
                })
                reminders_sent += 1
        
        _logger.info(f"✅ {reminders_sent} rappels envoyés")
        return reminders_sent
    
    @api.model
    def auto_reconcile_payments(self):
        """Rapprochement automatique AMÉLIORÉ des paiements"""
        _logger.info("=== Rapprochement automatique des paiements ===")
        
        reconciled = 0
        errors = 0
        
        # 1. Rapprocher les paiements confirmés sans factures liées
        unreconciled_payments = self.env['encaissement.payment'].search([
            ('state', '=', 'confirmed'),
            ('invoice_ids', '=', False)
        ])
        
        for payment in unreconciled_payments:
            try:
                # Chercher les factures impayées du client
                invoices = self.env['account.move'].search([
                    ('move_type', '=', 'out_invoice'),
                    ('partner_id', '=', payment.partner_id.id),
                    ('payment_state', 'in', ['not_paid', 'partial']),
                    ('remaining_amount', '>', 0)
                ], order='invoice_date_due asc')
                
                if invoices:
                    payment.write({'invoice_ids': [(6, 0, invoices.ids)]})
                    payment.action_paid()
                    reconciled += 1
                    _logger.info(f"✅ Paiement {payment.reference} rapproché avec {len(invoices)} facture(s)")
            except Exception as e:
                errors += 1
                _logger.error(f"❌ Erreur rapprochement {payment.reference}: {e}")
        
        # 2. Nettoyer les paiements partiels
        partial_payments = self.env['encaissement.payment'].search([
            ('state', '=', 'paid'),
            ('remaining_to_allocate', '>', 0)
        ])
        
        for payment in partial_payments:
            try:
                remaining = payment.remaining_to_allocate
                if remaining > 0:
                    # Chercher d'autres factures à payer
                    other_invoices = self.env['account.move'].search([
                        ('move_type', '=', 'out_invoice'),
                        ('partner_id', '=', payment.partner_id.id),
                        ('payment_state', 'in', ['not_paid', 'partial']),
                        ('remaining_amount', '>', 0),
                        ('id', 'not in', payment.invoice_ids.ids)
                    ], order='invoice_date_due asc', limit=1)
                    
                    if other_invoices:
                        payment.write({'invoice_ids': [(4, other_invoices.id)]})
                        reconciled += 1
                        _logger.info(f"✅ Paiement partiel {payment.reference} complété avec facture {other_invoices.name}")
            except Exception as e:
                _logger.error(f"❌ Erreur paiement partiel {payment.reference}: {e}")
        
        _logger.info(f"✅ Rapprochement terminé: {reconciled} succès, {errors} erreurs")
        return reconciled
    
    @api.model
    def generate_monthly_report(self):
        """Génération du rapport mensuel"""
        _logger.info("=== Génération du rapport mensuel ===")
        
        today = date.today()
        first_day = today.replace(day=1)
        
        encaissements = self.env['encaissement.payment'].search([
            ('date', '>=', first_day),
            ('date', '<=', today),
            ('state', '=', 'paid')
        ])
        
        total_encaissements = sum(encaissements.mapped('amount'))
        
        _logger.info(f"📊 Rapport mensuel - Encaissements: {total_encaissements:.2f} €")
        return total_encaissements