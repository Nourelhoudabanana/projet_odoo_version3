from odoo import models, fields, api
import io
import xlsxwriter
from odoo.exceptions import UserError
from datetime import datetime

class EncaissementReportXLSX(models.AbstractModel):
    _name = 'report.projet_stage_fin_etude.encaissement_report_xlsx'
    _inherit = 'report.report_xlsx.abstract'
    
    def generate_xlsx_report(self, workbook, data, objects):
        # Formatages
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#2ecc71',
            'color': 'white',
            'align': 'center',
            'border': 1
        })
        cell_format = workbook.add_format({'border': 1, 'align': 'left'})
        money_format = workbook.add_format({'border': 1, 'align': 'right', 'num_format': '#,##0.00 €'})
        date_format = workbook.add_format({'border': 1, 'align': 'center', 'num_format': 'dd/mm/yyyy'})
        
        # Sheet 1: Encaissements
        sheet1 = workbook.add_worksheet('Encaissements')
        headers = ['Référence', 'Client', 'Montant', 'Date', 'Mode', 'État', 'Factures liées']
        
        for col, header in enumerate(headers):
            sheet1.write(0, col, header, header_format)
            sheet1.set_column(col, col, 20)
        
        row = 1
        total = 0
        for enc in objects:
            sheet1.write(row, 0, enc.reference, cell_format)
            sheet1.write(row, 1, enc.partner_id.name, cell_format)
            sheet1.write(row, 2, enc.amount, money_format)
            sheet1.write(row, 3, enc.date, date_format)
            sheet1.write(row, 4, dict(enc._fields['payment_method'].selection).get(enc.payment_method), cell_format)
            sheet1.write(row, 5, dict(enc._fields['state'].selection).get(enc.state), cell_format)
            sheet1.write(row, 6, ', '.join(enc.invoice_ids.mapped('name')), cell_format)
            total += enc.amount
            row += 1
        
        sheet1.write(row, 1, 'TOTAL GÉNÉRAL', header_format)
        sheet1.write(row, 2, total, money_format)
        
        # Sheet 2: Résumé par client
        sheet2 = workbook.add_worksheet('Résumé par Client')
        headers2 = ['Client', 'Nombre paiements', 'Montant total']
        for col, header in enumerate(headers2):
            sheet2.write(0, col, header, header_format)
        
        clients_data = {}
        for enc in objects:
            client = enc.partner_id.name
            if client not in clients_data:
                clients_data[client] = {'count': 0, 'total': 0}
            clients_data[client]['count'] += 1
            clients_data[client]['total'] += enc.amount
        
        row = 1
        for client, data in clients_data.items():
            sheet2.write(row, 0, client, cell_format)
            sheet2.write(row, 1, data['count'], cell_format)
            sheet2.write(row, 2, data['total'], money_format)
            row += 1

class DecaissementReportXLSX(models.AbstractModel):
    _name = 'report.projet_stage_fin_etude.decaissement_report_xlsx'
    _inherit = 'report.report_xlsx.abstract'
    
    def generate_xlsx_report(self, workbook, data, objects):
        header_format = workbook.add_format({'bold': True, 'bg_color': '#e74c3c', 'color': 'white', 'align': 'center', 'border': 1})
        cell_format = workbook.add_format({'border': 1, 'align': 'left'})
        money_format = workbook.add_format({'border': 1, 'align': 'right', 'num_format': '#,##0.00 €'})
        
        sheet = workbook.add_worksheet('Décaissements')
        headers = ['Référence', 'Fournisseur', 'Montant', 'Date', 'Mode', 'État']
        
        for col, header in enumerate(headers):
            sheet.write(0, col, header, header_format)
            sheet.set_column(col, col, 20)
        
        row = 1
        total = 0
        for dec in objects:
            sheet.write(row, 0, dec.reference, cell_format)
            sheet.write(row, 1, dec.partner_id.name, cell_format)
            sheet.write(row, 2, dec.amount, money_format)
            sheet.write(row, 3, dec.date, cell_format)
            sheet.write(row, 4, dict(dec._fields['payment_method'].selection).get(dec.payment_method), cell_format)
            sheet.write(row, 5, dict(dec._fields['state'].selection).get(dec.state), cell_format)
            total += dec.amount
            row += 1
        
        sheet.write(row, 1, 'TOTAL', header_format)
        sheet.write(row, 2, total, money_format)