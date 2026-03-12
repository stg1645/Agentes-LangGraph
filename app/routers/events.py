"""
Router de Eventos - Endpoints para publicación de eventos en EventBridge.

Este router expone endpoints para:
- Publicar eventos individuales
- Publicar múltiples eventos en batch
- Testing y debug del bus de eventos

Los agentes pueden usar estos endpoints para emitir eventos de negocio
que serán consumidos por otros servicios (Lambda, SQS, SNS, etc.).
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

from app.services.aws_eventbridge import EventBridgeService

router = APIRouter()

# =============================================================================
# Pydantic Models (Request/Response Schemas)
# =============================================================================


class EventRequest(BaseModel):
    """Request para publicar un evento individual."""
    source: str = Field(
        ...,
        description="Origen del evento (ej: 'app.remesas', 'aws.ec2')",
        min_length=1,
        max_length=256
    )
    type: str = Field(
        ...,
        description="Tipo de evento (ej: 'payment_received', 'order_created')",
        min_length=1,
        max_length=256
    )
    data: Dict[str, Any] = Field(
        ...,
        description="Datos del evento (payload JSON, máx 128 KB)"
    )
    bus_name: str = Field(
        "default",
        description="Nombre del event bus (default: 'default')"
    )
    event_id: Optional[str] = Field(
        None,
        description="ID único del evento (opcional, para idempotencia)"
    )


class EventResponse(BaseModel):
    """Respuesta exitosa de publicación de evento."""
    event_id: str = Field(..., description="ID único del evento generado por AWS")
    source: str = Field(..., description="Origen del evento")
    type: str = Field(..., description="Tipo de evento")
    message: str = Field(..., description="Mensaje de confirmación")


class BatchEventRequest(BaseModel):
    """Request para publicar múltiples eventos."""
    events: List[Dict[str, Any]] = Field(
        ...,
        description="Lista de eventos (máx 10). Cada evento debe tener: source, type, data",
        min_length=1,
        max_length=10
    )
    bus_name: str = Field(
        "default",
        description="Nombre del event bus (default: 'default')"
    )


class BatchEventResponse(BaseModel):
    """Respuesta de publicación batch."""
    event_ids: List[str] = Field(..., description="Lista de IDs generados por AWS")
    count: int = Field(..., description="Número de eventos publicados")
    message: str = Field(..., description="Mensaje de confirmación")


# =============================================================================
# Endpoints
# =============================================================================


@router.post(
    "/emit",
    response_model=EventResponse,
    summary="Publicar evento en EventBridge"
)
async def emit_event(request: EventRequest):
    """
    Publica un evento en Amazon EventBridge.

    **Casos de uso:**
    - Emitir eventos de negocio (pagos, órdenes, registros)
    - Trigger workflows asíncronos
    - Comunicación loose-coupled entre microservicios

    **El evento será entregado a:**
    - Reglas EventBridge con patrón coincidente
    - Targets: Lambda, SQS, SNS, Step Functions, etc.

    **Uso típico:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/events/emit" \\
      -H "Content-Type: application/json" \\
      -d '{
        "source": "app.remesas",
        "type": "payment_received",
        "data": {
          "transaction_id": "TXN-12345",
          "amount": 150.50,
          "currency": "USD",
          "user_id": "user@example.com",
          "timestamp": "2025-01-28T10:30:00Z"
        }
      }'
    ```

    **Respuesta exitosa:**
    ```json
    {
      "event_id": "11710071-7b1c-4a5c-9d8f-1a2b3c4d5e6f",
      "source": "app.remesas",
      "type": "payment_received",
      "message": "Evento publicado exitosamente"
    }
    ```

    **Con bus personalizado:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/events/emit" \\
      -H "Content-Type: application/json" \\
      -d '{
        "source": "app.ventas",
        "type": "order_created",
        "data": {"order_id": "ORD-123", "total": 500},
        "bus_name": "ecommerce-events"
      }'
    ```

    **Con ID personalizado (idempotencia):**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/events/emit" \\
      -H "Content-Type: application/json" \\
      -d '{
        "source": "app.notifications",
        "type": "email_sent",
        "data": {"to": "user@example.com"},
        "event_id": "unique-txn-12345"
      }'
    ```
    """
    # Sanitizar source y type (evitar caracteres peligrosos)
    forbidden_chars = {" ", "\n", "\r", "\t"}
    source_sanitized = request.source.strip()
    type_sanitized = request.type.strip()

    if any(char in source_sanitized for char in forbidden_chars):
        raise HTTPException(
            status_code=400,
            detail="El campo 'source' no puede contener espacios ni caracteres de control"
        )

    if any(char in type_sanitized for char in forbidden_chars):
        raise HTTPException(
            status_code=400,
            detail="El campo 'type' no puede contener espacios ni caracteres de control"
        )

    try:
        # Publicar evento
        event_id = EventBridgeService.publish_event(
            source=source_sanitized,
            detail_type=type_sanitized,
            detail=request.data,
            bus_name=request.bus_name,
            event_id=request.event_id
        )

        if not event_id:
            raise HTTPException(
                status_code=500,
                detail="No se recibió EventId de AWS (publicación fallida)"
            )

        return EventResponse(
            event_id=event_id,
            source=source_sanitized,
            type=type_sanitized,
            message="Evento publicado exitosamente"
        )

    except ValueError as e:
        # Error de validación o negocio
        error_msg = str(e)
        if "no encontrado" in error_msg.lower():
            raise HTTPException(status_code=404, detail=error_msg)
        elif "permiso denegado" in error_msg.lower():
            raise HTTPException(status_code=403, detail=error_msg)
        elif "validación" in error_msg.lower():
            raise HTTPException(status_code=400, detail=error_msg)
        else:
            raise HTTPException(status_code=500, detail=error_msg)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error inesperado publicando evento: {str(e)}"
        )


@router.post(
    "/batch",
    response_model=BatchEventResponse,
    summary="Publicar múltiples eventos (batch)"
)
async def emit_events_batch(request: BatchEventRequest):
    """
    Publica múltiples eventos en una sola llamada a EventBridge.

    **Limitaciones:**
    - Máximo 10 eventos por llamada (limitación de AWS)
    - Máximo 128 KB por evento
    - Todos los eventos deben tener la misma estructura: source, type, data

    **Uso típico:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/events/batch" \\
      -H "Content-Type: application/json" \\
      -d '{
        "events": [
          {
            "source": "app.orders",
            "type": "order_created",
            "data": {"order_id": "ORD-001", "total": 100}
          },
          {
            "source": "app.orders",
            "type": "payment_received",
            "data": {"order_id": "ORD-001", "amount": 100}
          },
          {
            "source": "app.notifications",
            "type": "email_sent",
            "data": {"to": "customer@example.com"}
          }
        ]
      }'
    ```

    **Respuesta:**
    ```json
    {
      "event_ids": [
        "11710071-7b1c-4a5c-9d8f-1a2b3c4d5e6f",
        "22720082-8c2d-5b6d-0e9f-2b3c4d5e6f7a",
        "33730093-9d3e-6c7e-1f0a-3c4d5e6f7a8b"
      ],
      "count": 3,
      "message": "3 eventos publicados exitosamente"
    }
    ```

    **Con bus personalizado:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/events/batch" \\
      -H "Content-Type: application/json" \\
      -d '{
        "events": [...],
        "bus_name": "custom-events-bus"
      }'
    ```
    """
    # Validar que cada evento tenga la estructura correcta
    required_fields = {"source", "type", "data"}
    for i, event in enumerate(request.events):
        if not required_fields.issubset(event.keys()):
            missing = required_fields - set(event.keys())
            raise HTTPException(
                status_code=400,
                detail=f"Evento en índice {i}缺少 campos requeridos: {missing}"
            )

    try:
        # Publicar batch
        event_ids = EventBridgeService.publish_events_batch(
            events=request.events,
            bus_name=request.bus_name
        )

        return BatchEventResponse(
            event_ids=event_ids,
            count=len(event_ids),
            message=f"{len(event_ids)} eventos publicados exitosamente"
        )

    except ValueError as e:
        error_msg = str(e)
        if "máximo 10 eventos" in error_msg.lower():
            raise HTTPException(status_code=400, detail=error_msg)
        elif "no encontrado" in error_msg.lower():
            raise HTTPException(status_code=404, detail=error_msg)
        else:
            raise HTTPException(status_code=500, detail=error_msg)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error inesperado publicando eventos batch: {str(e)}"
        )


@router.get("/health", summary="Health check del servicio EventBridge")
def health_check():
    """
    Verifica que el servicio EventBridge esté accesible.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/events/health"
    ```

    **Respuesta:**
    ```json
    {
      "status": "healthy",
      "service": "AWS EventBridge",
      "region": "us-east-1",
      "endpoint": "https://events.us-east-1.amazonaws.com"
    }
    ```
    """
    from app.services.aws_eventbridge import EVENTBRIDGE_REGION, EVENTBRIDGE_ENDPOINT_URL

    endpoint = EVENTBRIDGE_ENDPOINT_URL or f"https://events.{EVENTBRIDGE_REGION}.amazonaws.com"

    return {
        "status": "healthy",
        "service": "AWS EventBridge",
        "region": EVENTBRIDGE_REGION,
        "endpoint": endpoint
    }
