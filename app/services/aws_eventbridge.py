"""
Servicio AWS EventBridge para publicación de eventos.

Este servicio encapsula todas las operaciones con EventBridge:
- Publicación de eventos (PutEvents)
- Soporte para event buses personalizados
- Manejo automático de errores y retries

Las credenciales se obtienen de variables de entorno o del rol IAM del contenedor.
"""

import os
from typing import Dict, Any, Optional, List
import boto3
from botocore.exceptions import ClientError, BotoCoreError

# Configuración desde variables de entorno
EVENTBRIDGE_REGION = os.getenv("AWS_REGION", "us-east-1")
EVENTBRIDGE_ENDPOINT_URL = os.getenv("EVENTBRIDGE_ENDPOINT_URL")  # Para LocalStack

# Cliente EventBridge (singleton)
_eventbridge_client = None


def _get_eventbridge_client():
    """
    Obtiene o crea el cliente EventBridge de forma lazy.

    Las credenciales se inyectan automáticamente desde:
    - Variables de entorno (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY)
    - Rol IAM (cuando corre en ECS/EKS)
    - Archivo ~/.aws/credentials (desarrollo local)
    """
    global _eventbridge_client
    if _eventbridge_client is None:
        _eventbridge_client = boto3.client(
            "events",
            region_name=EVENTBRIDGE_REGION,
            endpoint_url=EVENTBRIDGE_ENDPOINT_URL,
        )
    return _eventbridge_client


class EventBridgeService:
    """
    Servicio estático para operaciones EventBridge.

    Uso:
        from app.services.aws_eventbridge import EventBridgeService

        # Publicar evento
        event_id = EventBridgeService.publish_event(
            source="app.remesas",
            detail_type="payment_received",
            detail={"monto": 100, "currency": "USD"}
        )

        # Publicar en bus personalizado
        event_id = EventBridgeService.publish_event(
            source="app.ventas",
            detail_type="order_created",
            detail={"order_id": "12345", "total": 500},
            bus_name="custom-events-bus"
        )
    """

    @staticmethod
    def publish_event(
        source: str,
        detail_type: str,
        detail: Dict[str, Any],
        bus_name: str = "default",
        event_id: Optional[str] = None,
        trace_header: Optional[str] = None
    ) -> Optional[str]:
        """
        Publica un evento en EventBridge.

        Args:
            source: Origen del evento (ej: "app.remesas", "aws.ec2")
                   Debe ser un string sin espacios, máximo 256 caracteres.
            detail_type: Tipo de evento (ej: "payment_received", "order_created")
                         Debe ser un string sin espacios, máximo 256 caracteres.
            detail: Diccionario con los datos del evento (máx 128 KB JSON)
            bus_name: Nombre del event bus (default: "default" bus)
                     Puede ser ARN o nombre del bus personalizado.
            event_id: ID único del evento (opcional, AWS genera uno si es None)
            trace_header: Header de trazabilidad para X-Ray (opcional)

        Returns:
            EventId generado por AWS (string) o None si falla

        Raises:
            ValueError: Si falla la publicación por validación o permisos
            ClientError: Si hay errores de AWS

        Examples:
            # Evento simple
            event_id = EventBridgeService.publish_event(
                source="app.remesas",
                detail_type="payment_received",
                detail={"amount": 100, "currency": "USD", "user_id": "123"}
            )

            # Evento con bus personalizado
            event_id = EventBridgeService.publish_event(
                source="app.ventas",
                detail_type="order_created",
                detail={
                    "order_id": "ORD-12345",
                    "customer_id": "CUST-67890",
                    "total": 500.00,
                    "items": ["item1", "item2"]
                },
                bus_name="ecommerce-events"
            )

            # Evento con ID personalizado (idempotencia)
            event_id = EventBridgeService.publish_event(
                source="app.notifications",
                detail_type="email_sent",
                detail={"to": "user@example.com", "subject": "Hello"},
                event_id="unique-id-12345"  # Reintentos con mismo ID no duplican
            )
        """
        try:
            client = _get_eventbridge_client()

            # Validar que detail sea un dict
            if not isinstance(detail, dict):
                raise ValueError(
                    f"El campo 'detail' debe ser un diccionario, recibido: {type(detail)}"
                )

            # Validar tamaño del detail (max 128 KB)
            import json
            detail_json = json.dumps(detail)
            if len(detail_json.encode('utf-8')) > 128 * 1024:
                raise ValueError(
                    "El payload del evento excede el tamaño máximo de 128 KB"
                )

            # Construir entrada del evento
            event_entry = {
                "Source": source,
                "DetailType": detail_type,
                "Detail": detail_json,
            }

            # Agregar EventBus solo si no es el default bus
            if bus_name != "default":
                event_entry["EventBus"] = bus_name

            # Agregar EventId si se proporciona (útil para idempotencia)
            if event_id:
                event_entry["EventId"] = event_id

            # Agregar TraceHeader si se proporciona (X-Ray)
            if trace_header:
                event_entry["TraceHeader"] = trace_header

            # Publicar evento
            response = client.put_events(Entries=[event_entry])

            # Verificar si hubo fallos en la publicación
            failed_entries = response.get("FailedEntryCount", 0)
            if failed_entries > 0:
                # Obtener detalles del error
                entries = response.get("Entries", [])
                if entries:
                    error_code = entries[0].get("ErrorCode", "Unknown")
                    error_message = entries[0].get("ErrorMessage", "No message")
                    raise ValueError(
                        f"Falló la publicación del evento: [{error_code}] {error_message}"
                    )
                else:
                    raise ValueError("Falló la publicación del evento: respuesta vacía")

            # Retornar EventId generado
            entries = response.get("Entries", [])
            if entries and entries[0].get("EventId"):
                return entries[0]["EventId"]

            return None

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_message = e.response.get("Error", {}).get("Message", str(e))

            # Errores comunes
            if error_code == "ValidationException":
                raise ValueError(
                    f"Error de validación EventBridge: {error_message}"
                )
            elif error_code == "AccessDeniedException":
                raise ValueError(
                    f"Permiso denegado para publicar en EventBridge: {error_message}"
                )
            elif error_code == "ResourceNotFoundException":
                raise ValueError(
                    f"Event bus no encontrado: {bus_name}"
                )
            else:
                raise ValueError(
                    f"Error AWS EventBridge [{error_code}]: {error_message}"
                )

        except BotoCoreError as e:
            raise ValueError(f"Error de conexión con AWS EventBridge: {str(e)}")

        except Exception as e:
            raise ValueError(f"Error inesperado publicando evento: {str(e)}")

    @staticmethod
    def publish_events_batch(
        events: List[Dict[str, Any]],
        bus_name: str = "default"
    ) -> List[Optional[str]]:
        """
        Publica múltiples eventos en una sola llamada (batch).

        Args:
            events: Lista de diccionarios con claves:
                    - source (str): Origen del evento
                    - detail_type (str): Tipo de evento
                    - detail (dict): Datos del evento
                    - event_id (str, opcional): ID único
            bus_name: Nombre del event bus (default: "default")

        Returns:
            Lista de EventIds generados por AWS (mismo orden que los eventos)

        Raises:
            ValueError: Si falla la publicación
            ClientError: Si hay errores de AWS

        Example:
            events = [
                {
                    "source": "app.orders",
                    "detail_type": "order_created",
                    "detail": {"order_id": "123", "total": 100}
                },
                {
                    "source": "app.orders",
                    "detail_type": "payment_received",
                    "detail": {"order_id": "123", "amount": 100}
                }
            ]
            event_ids = EventBridgeService.publish_events_batch(events)
        """
        if not events:
            return []

        if len(events) > 10:  # AWS limita a 10 eventos por llamada
            raise ValueError(
                f"Máximo 10 eventos por batch. Recibidos: {len(events)}"
            )

        try:
            client = _get_eventbridge_client()

            # Construir entries
            import json
            entries = []
            for event in events:
                detail_json = json.dumps(event["detail"])
                entry = {
                    "Source": event["source"],
                    "DetailType": event["detail_type"],
                    "Detail": detail_json,
                }

                if bus_name != "default":
                    entry["EventBus"] = bus_name

                if event.get("event_id"):
                    entry["EventId"] = event["event_id"]

                entries.append(entry)

            # Publicar batch
            response = client.put_events(Entries=entries)

            # Retornar EventIds
            result_entries = response.get("Entries", [])
            return [entry.get("EventId") for entry in result_entries]

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_message = e.response.get("Error", {}).get("Message", str(e))
            raise ValueError(
                f"Error AWS EventBridge [{error_code}]: {error_message}"
            )

        except BotoCoreError as e:
            raise ValueError(f"Error de conexión con AWS EventBridge: {str(e)}")

        except Exception as e:
            raise ValueError(f"Error inesperado publicando eventos: {str(e)}")
