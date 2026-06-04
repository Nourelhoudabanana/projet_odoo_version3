from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import date

class EncaissementPayment(models.Model):
    _name = 'encaissement.payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Encaissement Payment'
    _rec_name = 'reference'
    _order = 'date desc, id desc'

    # ========== MÉTHODE CREATE UNIQUE ==========
    @api.model
    def create(self, vals):
        if vals.get('reference', _('New')) == _('New'):
            vals['reference'] = self.env['ir.sequence'].next_by_code('encaissement.payment') or _('New')
        
        record = super(EncaissementPayment, self).create(vals)
        
        # Journal de traçabilité - AUTO
        try:
            self.env['payment.traceability.log'].sudo().create({
                'action': 'Création',
                'model_name': 'encaissement.payment',
                'record_id': record.id,
                'record_name': record.reference,
                'new_values': f"Paiement créé: {record.amount}€ - {record.payment_method}",
                'user_id': self.env.user.id,
            })
        except Exception:
            pass  # Ignorer les erreurs si la table n'existe pas encore
        
        return record

    # ========== CHAMPS PRINCIPAUX ==========
    reference = fields.Char(string='Référence', default=_('New'), readonly=True, tracking=True)
    name = fields.Char(string='Description', tracking=True)
    partner_id = fields.Many2one('res.partner', string='Client', required=True, tracking=True)
    amount = fields.Float(string='Montant', required=True, tracking=True)
    allocated_amount = fields.Float(string='Montant alloué', compute="_compute_allocated_amount", store=True)
    remaining_to_allocate = fields.Float(string='Reste à allouer', compute="_compute_allocated_amount", store=True)
    date = fields.Date(string='Date', default=fields.Date.today, required=True, tracking=True)
    
    # ========== MODE DE PAIEMENT ==========
    payment_method = fields.Selection([
        ('cash', 'Espèces'),
        ('check', 'Chèque'),
        ('bank', 'Virement Bancaire'),
    ], string='Mode de paiement', required=True, tracking=True, default='bank')
    
    check_number = fields.Char(string='Numéro de Chèque')
    bank_reference = fields.Char(string='Référence Bancaire')
    bank_account = fields.Char(string='Compte bancaire source')
    
    # ========== ÉTAT ==========
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé'),
        ('paid', 'Payé'),
        ('cancel', 'Annulé'),
    ], string='État', default='draft', tracking=True, required=True)
    
    # ========== RELATIONS ==========
    invoice_ids = fields.Many2many('account.move', string='Factures liées')
    invoice_count = fields.Integer(string='Nb factures', compute="_compute_invoice_count")
    linked_invoices_state = fields.Char(string='État factures', compute="_compute_linked_invoices_state")
    
    # ========== CHAMPS POUR RAPPORT ==========
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    user_id = fields.Many2one('res.users', string='Créé par', default=lambda self: self.env.user)
    
    @api.constrains('amount')
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Le montant doit être supérieur à 0"))
    
    @api.depends('amount', 'invoice_ids', 'invoice_ids.remaining_amount')
    def _compute_allocated_amount(self):
        for rec in self:
            total_invoice_amount = sum(rec.invoice_ids.mapped('remaining_amount')) if rec.invoice_ids else 0
            rec.allocated_amount = min(rec.amount, total_invoice_amount)
            rec.remaining_to_allocate = rec.amount - rec.allocated_amount
    
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.invoice_ids)
    
    def _compute_linked_invoices_state(self):
        for rec in self:
            states = []
            for invoice in rec.invoice_ids:
                if invoice.remaining_amount <= 0:
                    states.append('✅ Payée')
                elif invoice.paid_amount > 0:
                    states.append('🟡 Partielle')
                else:
                    states.append('🔴 Impayée')
            rec.linked_invoices_state = ', '.join(states) if states else 'Aucune'
    
    # ========== ACTIONS ==========
    def action_confirm(self):
        for rec in self:
            if not rec.invoice_ids:
                raise UserError(_("Veuillez sélectionner au moins une facture à payer"))
            
            total_invoice_amount = sum(rec.invoice_ids.mapped('remaining_amount'))
            if rec.amount > total_invoice_amount:
                raise UserError(_(
                    f"Le montant du paiement ({rec.amount} €) dépasse le total dû des factures sélectionnées ({total_invoice_amount} €)"
                ))
            
            rec.state = 'confirmed'
            rec.message_post(body=f"✅ Paiement confirmé pour un montant de {rec.amount} €")
    
    def action_paid(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(_("Seul un paiement confirmé peut être marqué comme payé"))
            
            # Mettre à jour chaque facture liée
            for invoice in rec.invoice_ids:
                total_residual = sum(rec.invoice_ids.mapped('remaining_amount'))
                if total_residual > 0:
                    payment_share = (invoice.remaining_amount / total_residual) * rec.amount
                else:
                    payment_share = rec.amount / len(rec.invoice_ids) if rec.invoice_ids else 0
                
                invoice.write({
                    'paid_amount': invoice.paid_amount + payment_share
                })
                if rec not in invoice.payment_ids:
                    invoice.write({
                        'payment_ids': [(4, rec.id)]
                    })
                invoice.message_post(body=f"💰 Paiement reçu : {payment_share:.2f} € (Réf: {rec.reference})")
            
            rec.state = 'paid'
            rec.message_post(body=f"💵 Paiement marqué comme payé - Montant: {rec.amount} €")
            
            for invoice in rec.invoice_ids:
                invoice.action_update_payment_state()
            
            # Mettre à jour le flux de trésorerie
            self.env['finance.cash.flow'].refresh_flow()
    
    def action_cancel(self):
        for rec in self:
            if rec.state == 'paid':
                for invoice in rec.invoice_ids:
                    invoice.write({
                        'paid_amount': max(0, invoice.paid_amount - rec.amount)
                    })
                    invoice.message_post(body=f"❌ Paiement annulé : {rec.amount} € (Réf: {rec.reference})")
                rec.state = 'cancel'
                rec.message_post(body=f"❌ Paiement annulé - Montant: {rec.amount} €")
            else:
                rec.state = 'cancel'
            
            # Mettre à jour le flux de trésorerie
            self.env['finance.cash.flow'].refresh_flow()
    
    def action_view_invoices(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Factures liées',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'target': 'current',
        }
    
    def action_print_receipt(self):
        """Imprimer le reçu de paiement"""
        return self.env.ref('projet_stage_fin_etude.report_payment_receipt').report_action(self)
    
    def action_send_receipt_by_email(self):
        """Envoyer le reçu par email"""
        template = self.env.ref('projet_stage_fin_etude.email_receipt_template', False)
        if template:
            template.send_mail(self.id, force_send=True)
        return True
    
    # ========== MÉTHODES POUR JOURNAL DE TRACABILITÉ ==========
    def write(self, vals):
        """Enregistrement automatique lors de la modification"""
        changes = []
        for rec in self:
            if 'state' in vals and rec.state != vals['state']:
                changes.append(f"État: {rec.state} → {vals['state']}")
            if 'amount' in vals and rec.amount != vals['amount']:
                changes.append(f"Montant: {rec.amount} → {vals['amount']}€")
        
        result = super(EncaissementPayment, self).write(vals)
        
        if changes:
            try:
                self.env['payment.traceability.log'].sudo().create({
                    'action': 'Modification',
                    'model_name': 'encaissement.payment',
                    'record_id': self.id,
                    'record_name': self.reference,
                    'old_values': '\n'.join(changes),
                    'new_values': 'Valeurs mises à jour',
                    'user_id': self.env.user.id,
                })
            except Exception:
                pass
        
        return result

    def unlink(self):
        """Enregistrement automatique lors de la suppression"""
        for rec in self:
            try:
                self.env['payment.traceability.log'].sudo().create({
                    'action': 'Suppression',
                    'model_name': 'encaissement.payment',
                    'record_id': rec.id,
                    'record_name': rec.reference,
                    'old_values': f"Suppression du paiement {rec.reference}",
                    'user_id': self.env.user.id,
                })
            except Exception:
                pass
        
        return super(EncaissementPayment, self).unlink()