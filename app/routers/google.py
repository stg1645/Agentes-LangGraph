"""
Router Google AI - Endpoints para modelos de Google AI Studio.

SDK MODERNO (2026): google-genai
- Soporte nativo para Imagen 3
- Sin warnings de depreciación
- API tipada y robusta

Este router expone endpoints para:
- Generación de imágenes con Google Imagen 3
- Consulta de estado del servicio
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

from app.services.google_ai_service import GoogleAIService
from app.services.aws_s3 import S3Service

router = APIRouter()


# =============================================================================
# Pydantic Models (Request/Response Schemas)
# =============================================================================


class Imagen3Request(BaseModel):
    """Request para generación de imagen con Imagen 3."""
    prompt: str = Field(
        ...,
        description="Descripción visual detallada (ej: 'Cinematic photography of a modern office...')"
    )
    aspect_ratio: str = Field(
        default="1:1",
        description="Relación de aspecto: '1:1', '3:4', '4:3', '16:9', '9:16'"
    )
    negative_prompt: Optional[str] = Field(
        default=None,
        description="Elementos a evitar en la generación (ej: 'blurry, low quality')"
    )
    seed: Optional[int] = Field(
        default=None,
        description="Semilla para reproducibilidad"
    )
    save_to_s3: bool = Field(
        default=True,
        description="Si debe persistir la imagen en S3 (default: true)"
    )
    s3_folder: str = Field(
        default="google_images",
        description="Carpeta en S3 para persistir la imagen"
    )


class Imagen3Response(BaseModel):
    """Respuesta exitosa de generación de imagen."""
    success: bool = Field(..., description="Si la generación fue exitosa")
    model: str = Field(..., description="Modelo usado")
    seed: Optional[int] = Field(None, description="Semilla usada")
    s3_url: Optional[str] = Field(None, description="URL pública en S3 (si se persistió)")
    object_key: Optional[str] = Field(None, description="Clave del objeto en S3")
    size_bytes: Optional[int] = Field(None, description="Tamaño en bytes")
    error: Optional[str] = Field(None, description="Mensaje de error si falló")


class ModelsResponse(BaseModel):
    """Respuesta con lista de modelos disponibles."""
    service: str = Field(..., description="Nombre del servicio")
    models: List[str] = Field(..., description="Lista de model IDs disponibles")


class HealthResponse(BaseModel):
    """Respuesta de health check."""
    status: str = Field(..., description="Estado del servicio")
    service: str = Field(..., description="Nombre del servicio")
    api_key_configured: bool = Field(..., description="Si la API key está configurada")
    sdk: str = Field(..., description="SDK utilizado")
    available_models: Optional[List[str]] = Field(None, description="Modelos disponibles")


# =============================================================================
# Endpoints
# =============================================================================


@router.post(
    "/generate-image",
    response_model=Imagen3Response,
    summary="Generar imagen con Google Imagen 3"
)
async def generate_image(request: Imagen3Request):
    """
    Genera una imagen profesional usando Google Imagen 3.

    **Modelos disponibles:**
    - `imagen-3.0-generate-001`: Modelo SOTA de Google para generación de imágenes

    **Aspect Ratios:**
    - `1:1`: 1024x1024 (cuadrado, ideal para LinkedIn)
    - `3:4`: 1024x1365 (vertical)
    - `4:3`: 1365x1024 (horizontal)
    - `16:9`: 1024x576 (banner, ideal para headers)
    - `9:16`: 576x1024 (stories, móvil)

    **Uso típico:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/google/generate-image" \\
      -H "Content-Type: application/json" \\
      -d '{
        "prompt": "Professional workspace with natural lighting, modern minimalist design, warm color palette",
        "aspect_ratio": "16:9",
        "negative_prompt": "blurry, low quality, text, watermark",
        "save_to_s3": true,
        "s3_folder": "linkedin_creator/images"
      }'
    ```

    **Generación sin persistencia en S3:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/google/generate-image" \\
      -H "Content-Type: application/json" \\
      -d '{
        "prompt": "Abstract geometric pattern",
        "save_to_s3": false
      }'
    ```

    **Control de calidad:**
    - `negative_prompt`: Elementos indeseados (ej: "cartoon, anime, low quality")
    - `seed`: Entero para reproducibilidad (útil para variaciones consistentes)
    - `save_to_s3`: Persistencia automática en S3 (default: true)

    **Respuesta exitosa:**
    ```json
    {
      "success": true,
      "model": "imagen-3.0-generate-001",
      "seed": 12345,
      "s3_url": "https://bucket.s3.region.amazonaws.com/folder/image.jpg",
      "object_key": "folder/image.jpg",
      "size_bytes": 245678
    }
    ```

    **Respuesta con error:**
    ```json
    {
      "success": false,
      "model": "imagen-3.0-generate-001",
      "error": "Error message here"
    }
    ```

    **Códigos de error:**
    - `400`: Parámetros inválidos
    - `401`: API key no configurada
    - `500`: Error del servicio Google AI
    """
    import time

    try:
        # 1. Generar imagen con Google Imagen 3
        result = GoogleAIService.generate_image_3(
            prompt=request.prompt,
            aspect_ratio=request.aspect_ratio,
            negative_prompt=request.negative_prompt,
            seed=request.seed
        )

        if not result.get("success"):
            error_msg = result.get("error", "Error desconocido")
            return Imagen3Response(
                success=False,
                model=result.get("model", "imagen-3.0-generate-001"),
                error=error_msg
            )

        # 2. Obtener bytes de la imagen
        image_bytes = result.get("image_bytes")
        if not image_bytes:
            return Imagen3Response(
                success=False,
                model=result.get("model", "imagen-3.0-generate-001"),
                error="No se recibieron datos binarios de la imagen"
            )

        # 3. Opcionalmente persistir en S3
        s3_url = None
        object_key = None
        size_bytes = len(image_bytes)

        if request.save_to_s3:
            timestamp = int(time.time())
            result_seed = result.get("seed", timestamp)
            custom_filename = f"google_imagen3_{result_seed}.jpg"

            s3_result = S3Service.upload_file_bytes(
                file_bytes=image_bytes,
                folder=request.s3_folder,
                custom_filename=custom_filename,
                content_type="image/jpeg"
            )

            if s3_result.get("success"):
                s3_url = s3_result.get("url")
                object_key = s3_result.get("object_key")
            else:
                # Warning: S3 falló pero la imagen se generó
                return Imagen3Response(
                    success=True,
                    model=result.get("model", "imagen-3.0-generate-001"),
                    seed=result.get("seed"),
                    size_bytes=size_bytes,
                    error=f"Imagen generada pero falló persistencia en S3: {s3_result.get('error')}"
                )

        # 4. Retornar respuesta exitosa
        return Imagen3Response(
            success=True,
            model=result.get("model", "imagen-3.0-generate-001"),
            seed=result.get("seed"),
            s3_url=s3_url,
            object_key=object_key,
            size_bytes=size_bytes
        )

    except ValueError as e:
        # Error de configuración (API key faltante)
        raise HTTPException(status_code=401, detail=str(e))

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error inesperado: {str(e)}"
        )


@router.get(
    "/models",
    response_model=ModelsResponse,
    summary="Listar modelos disponibles"
)
def list_models():
    """
    Retorna la lista de modelos de Google AI disponibles.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/google/models"
    ```

    **Respuesta:**
    ```json
    {
      "service": "Google AI Studio",
      "models": [
        "imagen-3.0-generate-001"
      ]
    }
    ```
    """
    return ModelsResponse(
        service="Google AI Studio",
        models=["imagen-3.0-generate-001"]
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check del servicio Google AI"
)
def health_check():
    """
    Verifica que el servicio Google AI esté accesible y configurado.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/google/health"
    ```

    **Respuesta saludable:**
    ```json
    {
      "status": "healthy",
      "service": "Google AI Studio",
      "api_key_configured": true,
      "sdk": "google-genai (modern 2026)",
      "available_models": ["imagen-3.0-generate-001", "gemini-2.0-flash-exp"]
    }
    ```

    **Respuesta sin API key:**
    ```json
    {
      "status": "unconfigured",
      "service": "Google AI Studio",
      "api_key_configured": false,
      "sdk": "google-genai (modern 2026)",
      "available_models": ["imagen-3.0-generate-001", "gemini-2.0-flash-exp"]
    }
    ```
    """
    health_data = GoogleAIService.health_check()
    return HealthResponse(**health_data)
