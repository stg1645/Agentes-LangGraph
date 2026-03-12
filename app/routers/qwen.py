"""
Router Qwen - Endpoints para modelos de Alibaba Cloud DashScope.

Este router expone endpoints para:
- Generación de texto con modelos Qwen (qwen-max, qwen-plus, qwen-turbo)
- Análisis de imágenes con modelos de visión (qwen-vl-max, qwen-vl-plus)
- Generación de imágenes (wanx-v1)
- Procesamiento de audio (paraformer-v1, cosyvoice-v1)

Los agentes pueden usar estos endpoints para acceder a los modelos de Alibaba Cloud.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

from app.services.alibaba_qwen import QwenService

router = APIRouter()


# =============================================================================
# Pydantic Models (Request/Response Schemas)
# =============================================================================


class QwenGenerateRequest(BaseModel):
    """Request para generación con modelo Qwen."""
    model: str = Field(
        ...,
        description="ID del modelo (ej: 'qwen-max', 'qwen-vl-plus', 'wanx-v1')"
    )
    prompt: str = Field(
        ...,
        description="Texto de entrada para el modelo"
    )
    parameters: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Parámetros adicionales (temperature, top_p, seed, etc.)"
    )


class QwenGenerateResponse(BaseModel):
    """Respuesta exitosa de generación."""
    status_code: int = Field(..., description="HTTP status code de DashScope")
    request_id: str = Field(..., description="ID único de la solicitud")
    output: Optional[Dict[str, Any]] = Field(None, description="Salida del modelo")
    usage: Optional[Dict[str, Any]] = Field(None, description="Tokens consumidos")


class QwenModelsResponse(BaseModel):
    """Respuesta con lista de modelos disponibles."""
    status_code: int = Field(..., description="HTTP status code")
    models: List[str] = Field(..., description="Lista de model IDs disponibles")


class HealthResponse(BaseModel):
    """Respuesta de health check."""
    status: str = Field(..., description="Estado del servicio")
    service: str = Field(..., description="Nombre del servicio")
    api_key_configured: bool = Field(..., description="Si la API key está configurada")
    available_models: Optional[List[str]] = Field(None, description="Modelos disponibles")


# =============================================================================
# Endpoints
# =============================================================================


@router.post(
    "/generate",
    response_model=QwenGenerateResponse,
    summary="Generar texto con modelo Qwen"
)
async def generate_qwen(request: QwenGenerateRequest):
    """
    Genera texto usando un modelo de Alibaba Cloud DashScope.

    **Modelos disponibles:**
    - `qwen-max`: Modelo más inteligente para razonamiento complejo
    - `qwen-plus`: Balanceado entre costo y rendimiento
    - `qwen-turbo`: El más veloz y económico
    - `qwen-vl-max`: Análisis de imágenes complejas
    - `qwen-vl-plus`: Opción balanceada para visión
    - `wanx-v1`: Generación de imágenes artísticas

    **Uso típico (LLM):**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/qwen/generate" \\
      -H "Content-Type: application/json" \\
      -d '{
        "model": "qwen-max",
        "prompt": "Explica la teoría de la relatividad en términos simples",
        "parameters": {"temperature": 0.7}
      }'
    ```

    **Uso con visión (multimodal):**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/qwen/generate" \\
      -H "Content-Type: application/json" \\
      -d '{
        "model": "qwen-vl-max",
        "prompt": "¿Qué ves en esta imagen?",
        "image": "https://example.com/image.jpg"
      }'
    ```

    **Control de parámetros:**
    - `temperature`: 0.0 (determinista) a 1.0 (creativo)
    - `top_p`: 0.0 a 1.0 (nucleus sampling)
    - `seed`: Entero para reproducibilidad
    - `max_tokens`: Máximo tokens en la respuesta

    **Respuesta:**
    ```json
    {
      "status_code": 200,
      "request_id": "request-abc-123",
      "output": {
        "text": "La teoría de la relatividad...",
        "choices": [{"message": {"role": "assistant", "content": "..."}}]
      },
      "usage": {
        "input_tokens": 15,
        "output_tokens": 150,
        "total_tokens": 165
      }
    }
    ```

    **Códigos de error:**
    - `400`: Parámetros inválidos
    - `401`: API key no configurada o inválida
    - `500`: Error del servicio DashScope
    """
    try:
        # Invocar modelo
        result = QwenService.call_model(
            model=request.model,
            prompt=request.prompt,
            parameters=request.parameters
        )

        return QwenGenerateResponse(**result)

    except ValueError as e:
        # Error de negocio (API key no configurada, modelo inválido, etc.)
        error_msg = str(e)

        if "API_KEY" in error_msg.upper():
            raise HTTPException(status_code=401, detail=error_msg)
        elif "API error" in error_msg:
            raise HTTPException(status_code=500, detail=error_msg)
        else:
            raise HTTPException(status_code=400, detail=error_msg)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error inesperado: {str(e)}"
        )


@router.get(
    "/models",
    response_model=QwenModelsResponse,
    summary="Listar modelos disponibles"
)
def list_models():
    """
    Retorna la lista de modelos de Qwen disponibles.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/qwen/models"
    ```

    **Respuesta:**
    ```json
    {
      "status_code": 200,
      "models": [
        "qwen-max",
        "qwen-plus",
        "qwen-turbo",
        "qwen-vl-max",
        "qwen-vl-plus",
        "wanx-v1",
        "paraformer-v1",
        "cosyvoice-v1"
      ]
    }
    ```
    """
    return QwenModelsResponse(
        status_code=200,
        models=QwenService.get_models_list()
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check del servicio Qwen"
)
def health_check():
    """
    Verifica que el servicio DashScope esté accesible y configurado.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/qwen/health"
    ```

    **Respuesta:**
    ```json
    {
      "status": "healthy",
      "service": "Alibaba Cloud DashScope",
      "api_key_configured": true,
      "available_models": ["qwen-max", "qwen-plus", ...]
    }
    ```

    **Respuesta sin API key:**
    ```json
    {
      "status": "unconfigured",
      "service": "Alibaba Cloud DashScope",
      "api_key_configured": false,
      "available_models": ["qwen-max", "qwen-plus", ...]
    }
    ```
    """
    health_data = QwenService.health_check()
    return HealthResponse(**health_data)
