import logging

_logger = logging.getLogger(__name__)

def drop_views(cr, registry):
    """Supprime les vues problématiques"""
    try:
        cr.execute("DROP VIEW IF EXISTS encaissement_payment CASCADE")
        cr.execute("DROP VIEW IF EXISTS supplier_payment CASCADE")
        _logger.info("✅ Vues supprimées avec succès")
    except Exception as e:
        _logger.error(f"Erreur lors de la suppression des vues: {e}")