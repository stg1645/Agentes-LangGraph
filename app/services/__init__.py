"""
Servicios compartidos del proyecto.

Estos módulos contienen lógica reutilizable para integraciones externas:
- AWS S3 (almacenamiento de archivos)
- AWS Lambda (ejecución de funciones serverless)
- AWS EventBridge (publicación de eventos)
- Stripe (procesamiento de pagos)
- Email (envío de notificaciones)

Los servicios se inyectan en los nodos de los agentes según necesidad.
"""

from app.services.aws_s3 import S3Service
from app.services.aws_lambda import LambdaService
from app.services.aws_eventbridge import EventBridgeService

__all__ = ["S3Service", "LambdaService", "EventBridgeService"]
