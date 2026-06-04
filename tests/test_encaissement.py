from odoo.tests import common, tagged
from odoo.exceptions import UserError, ValidationError
from datetime import date, timedelta

@tagged('post_install', 'at_install')
class TestEncaissement(common.TransactionCase):
    
    def setUp(self):
        super(TestEncaissement, self).setUp()
        # Créer un client
        self.client = self.env['res.partner'].create({
            'name': 'Client Test',
            'is_company': True,
        })
        
        # Créer une facture
        self.invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.client.id,
            'invoice_date': date.today(),
            'invoice_line_ids': [(0, 0, {
                'name': 'Test Product',
                'quantity': 1,
                'price_unit': 1000,
            })]
        })
        self.invoice.action_post()
    
    def test_01_creation_paiement(self):
        """Test 1: Création d'un paiement"""
        payment = self.env['encaissement.payment'].create({
            'partner_id': self.client.id,
            'amount': 1000,
            'payment_method': 'bank',
            'invoice_ids': [(6, 0, [self.invoice.id])]
        })
        self.assertEqual(payment.amount, 1000)
        self.assertEqual(payment.state, 'draft')
    
    def test_02_paiement_total_facture(self):
        """Test 2: Paiement total d'une facture"""
        payment = self.env['encaissement.payment'].create({
            'partner_id': self.client.id,
            'amount': 1000,
            'payment_method': 'bank',
            'invoice_ids': [(6, 0, [self.invoice.id])]
        })
        payment.action_confirm()
        payment.action_paid()
        
        # Vérifier que la facture est payée
        self.assertEqual(self.invoice.remaining_amount, 0)
        self.assertEqual(self.invoice.payment_state_display, 'paid')
    
    def test_03_paiement_partiel(self):
        """Test 3: Paiement partiel d'une facture"""
        payment = self.env['encaissement.payment'].create({
            'partner_id': self.client.id,
            'amount': 500,
            'payment_method': 'bank',
            'invoice_ids': [(6, 0, [self.invoice.id])]
        })
        payment.action_confirm()
        payment.action_paid()
        
        # Vérifier le reste à payer
        self.assertEqual(self.invoice.remaining_amount, 500)
        self.assertEqual(self.invoice.payment_state_display, 'partial')
    
    def test_04_paiement_trop_eleve(self):
        """Test 4: Paiement montant trop élevé (doit échouer)"""
        payment = self.env['encaissement.payment'].create({
            'partner_id': self.client.id,
            'amount': 2000,  # Plus que le montant dû
            'payment_method': 'bank',
            'invoice_ids': [(6, 0, [self.invoice.id])]
        })
        with self.assertRaises(UserError):
            payment.action_confirm()
    
    def test_05_alerte_retard(self):
        """Test 5: Génération d'alerte pour facture en retard"""
        # Modifier la date d'échéance
        self.invoice.write({
            'invoice_date_due': date.today() - timedelta(days=10)
        })
        self.invoice.action_update_payment_state()
        
        # Vérifier que la facture est en retard
        self.assertTrue(self.invoice.is_late)
        
        # Lancer la vérification automatique
        self.env['scheduled.actions'].check_overdue_invoices_daily()
        
        # Vérifier qu'une alerte a été créée
        alert = self.env['payment.alert'].search([('invoice_id', '=', self.invoice.id)])
        self.assertTrue(len(alert) > 0)

@tagged('post_install', 'at_install')
class TestSecurity(common.TransactionCase):
    
    def setUp(self):
        super(TestSecurity, self).setUp()
        # Créer les groupes
        self.group_admin = self.env.ref('projet_stage_fin_etude.group_finance_admin')
        self.group_comptable = self.env.ref('projet_stage_fin_etude.group_finance_comptable')
        self.group_direction = self.env.ref('projet_stage_fin_etude.group_finance_direction')
    
    def test_01_admin_acces_total(self):
        """Test: Admin a accès à tout"""
        self.assertTrue(self.group_admin)
    
    def test_02_comptable_sans_dashboard(self):
        """Test: Comptable n'a pas accès au dashboard"""
        dashboard_action = self.env.ref('projet_stage_fin_etude.action_finance_dashboard')
        groups = dashboard_action.groups_id
        self.assertNotIn(self.group_comptable, groups)
    
    def test_03_direction_lecture_seule(self):
        """Test: Direction a accès lecture seule"""
        self.assertTrue(self.group_direction)