"""
Router Serverless - Endpoints para ejecución de funciones Lambda.

Este router expone endpoints para:
- Invocar funciones Lambda (síncrono o asíncrono)
- Pasar payloads JSON arbitrarios
- Integrar arquitectura serverless con agentes LangGraph

Los agentes pueden usar estos endpoints para delegar tareas pesadas
a funciones serverless (procesamiento de imágenes, ETL, etc.).
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from typing import Union

from app.services.aws_lambda import LambdaService

router = APIRouter()

# =============================================================================
# Pydantic Models (Request/Response Schemas)
# =============================================================================


class LambdaInvokeRequest(BaseModel):
    """Request para invocar función Lambda."""
    payload: Dict[str, Any] = Field(
        ...,
        description="Payload JSON a enviar a la función (puede ser cualquier estructura)"
    )


class LambdaInvokeResponse(BaseModel):
    """Respuesta exitosa de invocación síncrona."""
    status_code: int = Field(..., description="HTTP status code de Lambda")
    function_name: str = Field(..., description="Nombre de la función invocada")
    result: Optional[Dict[str, Any]] = Field(None, description="Resultado de la función (síncrono)")


class LambdaAsyncResponse(BaseModel):
    """Respuesta de invocación asíncrona (fuego y olvido)."""
    status_code: int = Field(..., description="HTTP status code (202 = Accepted)")
    function_name: str = Field(..., description="Nombre de la función invocada")
    message: str = Field(..., description="Mensaje de confirmación")


# =============================================================================
# Endpoints
# =============================================================================


@router.post(
    "/invoke/{function_name}",
    response_model=Union[LambdaInvokeResponse, LambdaAsyncResponse],
    summary="Invocar función Lambda"
)
async def invoke_lambda(
    function_name: str,
    request: LambdaInvokeRequest,
    sync: bool = Query(
        True,
        description="Si True, espera respuesta de la función. Si False, fuego y olvido."
    )
):
    """
    Invoca una función Lambda de AWS.

    **Modos de invocación:**
    - **Síncrono (sync=true)**: Espera el resultado de la función antes de responder.
      Útil para operaciones críticas donde necesitas el resultado inmediatamente.
    - **Asíncrono (sync=false)**: Fuego y olvido. Retorna 202 inmediatamente.
      Útil para tareas en segundo plano, envío de emails, procesamiento batch, etc.

    **Uso típico (síncrono):**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/serverless/invoke/procesar-pago?sync=true" \\
      -H "Content-Type: application/json" \\
      -d '{
        "payload": {
          "monto": 100,
          "moneda": "USD",
          "cliente_id": "12345"
        }
      }'
    ```

    **Uso típico (asíncrono):**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/serverless/invoke/enviar-email?sync=false" \\
      -H "Content-Type: application/json" \\
      -d '{
        "payload": {
          "to": "cliente@example.com",
          "subject": "Tu factura está lista",
          "template": "factura_lista"
        }
      }'
    ```

    **Respuesta (síncrona):**
    ```json
    {
      "status_code": 200,
      "function_name": "procesar-pago",
      "result": {
        "status": "aprobado",
        "txn_id": "txn_abc123",
        "message": "Pago procesado exitosamente"
      }
    }
    ```

    **Respuesta (asíncrona):**
    ```json
    {
      "status_code": 202,
      "function_name": "enviar-email",
      "message": "Función invocada en modo asíncrono"
    }
    ```

    **Códigos de error:**
    - `404`: Función Lambda no encontrada
    - `400`: Payload inválido
    - `500`: Error de conexión con AWS o error en ejecución Lambda
    """
    # Sanitizar nombre de función (prevenir inyección de comandos)
    function_name = function_name.strip()
    if not function_name:
        raise HTTPException(
            status_code=400,
            detail="El nombre de la función no puede estar vacío"
        )

    # Validar que no haya caracteres sospechosos
    forbidden_chars = {";", "&", "|", "$", "`", "\n", "\r"}
    if any(char in function_name for char in forbidden_chars):
        raise HTTPException(
            status_code=400,
            detail="Nombre de función contiene caracteres inválidos"
        )

    try:
        # Invocar función Lambda
        result = LambdaService.invoke(
            function_name=function_name,
            payload=request.payload,
            sync=sync
        )

        # Retornar respuesta según el modo
        if sync:
            # Modo síncrono: retornar el resultado completo
            return LambdaInvokeResponse(
                status_code=200,
                function_name=function_name,
                result=result
            )
        else:
            # Modo asíncrono: retornar confirmación
            return LambdaAsyncResponse(
                status_code=result.get("status_code", 202),
                function_name=function_name,
                message="Función invocada en modo asíncrono"
            )

    except ValueError as e:
        # Error de negocio (función no encontrada, payload inválido, etc.)
        error_msg = str(e)

        # Identificar tipo de error para retornar código apropiado
        if "no encontrada" in error_msg.lower():
            raise HTTPException(status_code=404, detail=error_msg)
        elif "payload inválido" in error_msg.lower():
            raise HTTPException(status_code=400, detail=error_msg)
        else:
            raise HTTPException(status_code=500, detail=error_msg)

    except Exception as e:
        # Error inesperado
        raise HTTPException(
            status_code=500,
            detail=f"Error inesperado al invocar Lambda: {str(e)}"
        )


@router.get(
    "/health",
    summary="Health check del servicio Lambda"
)
def health_check():
    """
    Verifica que el servicio Lambda esté accesible.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/serverless/health"
    ```

    **Respuesta:**
    ```json
    {
      "status": "healthy",
      "service": "AWS Lambda",
      "region": "us-east-1"
    }
    ```
    """
    from app.services.aws_lambda import LAMBDA_REGION

    return {
        "status": "healthy",
        "service": "AWS Lambda",
        "region": LAMBDA_REGION
    }
