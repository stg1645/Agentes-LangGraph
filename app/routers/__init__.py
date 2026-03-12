"""
Routers utilitarios generales.

Estos endpoints no pertenecen a un agente específico sino que son
servicios horizontales del sistema:
- Storage (subida/descarga de archivos)
- Webhooks (recepción de eventos externos)
- Health checks (monitoreo)
"""

from app.routers.storage import router as storage_router

__all__ = ["storage_router"]
