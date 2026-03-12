"""
Router de Almacenamiento - Endpoints para gestión de archivos.

Este router expone endpoints para:
- Subir archivos a S3
- Listar archivos en S3
- Generar URLs temporales

Los agentes pueden usar estos endpoints para procesar documentos,
imágenes, PDFs, etc.
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from typing import List, Optional
from pydantic import BaseModel, Field

from app.services import S3Service

router = APIRouter()

# =============================================================================
# Pydantic Models (Response Schemas)
# =============================================================================


class UploadResponse(BaseModel):
    """Respuesta exitosa de subida de archivo."""
    url: str = Field(..., description="URL pública del archivo en S3")
    filename: str = Field(..., description="Nombre original del archivo")
    size: Optional[int] = Field(None, description="Tamaño en bytes (si está disponible)")


class FileMetadata(BaseModel):
    """Metadatos de un archivo en S3."""
    key: str = Field(..., description="Clave única del objeto en S3")
    size: int = Field(..., description="Tamaño en bytes")
    url: str = Field(..., description="URL pública del archivo")


class ListFilesResponse(BaseModel):
    """Respuesta de listado de archivos."""
    count: int = Field(..., description="Número total de archivos encontrados")
    prefix: str = Field(..., description="Prefijo usado para filtrar")
    files: List[FileMetadata] = Field(..., description="Lista de archivos")


class PresignedURLResponse(BaseModel):
    """Respuesta de URL presignada."""
    url: str = Field(..., description="URL temporal para acceder al archivo")
    expires_in: int = Field(..., description="Segundos hasta expiración")


# =============================================================================
# Endpoints
# =============================================================================


@router.post("/upload", response_model=UploadResponse, summary="Subir archivo a S3")
async def upload_file(
    file: UploadFile = File(..., description="Archivo a subir (máx 10MB)"),
    folder: str = Query("uploads", description="Carpeta de destino en S3"),
):
    """
    Sube un archivo a S3 y retorna la URL pública.

    **Validaciones:**
    - Tamaño máximo: 10MB
    - Extensiones permitidas: png, jpg, jpeg, pdf, txt, csv

    **Uso típico:**
    ```bash
    curl -X POST "http://localhost:8000/api/v1/storage/upload?folder=facturas" \\
      -H "Content-Type: multipart/form-data" \\
      -F "file=@documento.pdf"
    ```

    **Respuesta:**
    ```json
    {
      "url": "https://bucket.s3.us-east-1.amazonaws.com/uploads/uuid.pdf",
      "filename": "documento.pdf",
      "size": 245678
    }
    ```
    """
    # Validar tamaño (FastAPI ya lo lee en memoria, así que verificamos content-length)
    if file.size and file.size > 10 * 1024 * 1024:  # 10MB
        raise HTTPException(
            status_code=413,
            detail="El archivo excede el tamaño máximo de 10MB"
        )

    # Validar extensión
    allowed_extensions = {"png", "jpg", "jpeg", "pdf", "txt", "csv", "docx", "xlsx"}
    file_extension = file.filename.split(".")[-1].lower() if "." in file.filename else ""
    if file_extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Extensión no permitida: .{file_extension}. Permitidas: {', '.join(allowed_extensions)}"
        )

    # Sanitizar folder (prevenir path traversal)
    folder = folder.replace("..", "").replace("/", "").replace("\\", "")
    if not folder:
        folder = "uploads"

    # Subir a S3
    try:
        url = await S3Service.upload_file(file, folder=folder)
        return UploadResponse(
            url=url,
            filename=file.filename,
            size=file.size
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list", response_model=ListFilesResponse, summary="Listar archivos en S3")
def list_files(
    prefix: str = Query("", description="Prefijo para filtrar (ej: 'uploads/', 'facturas/')"),
    limit: int = Query(100, ge=1, le=1000, description="Máximo número de resultados")
):
    """
    Lista archivos en S3 con un prefijo dado.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/storage/list?prefix=facturas/&limit=50"
    ```

    **Respuesta:**
    ```json
    {
      "count": 3,
      "prefix": "facturas/",
      "files": [
        {
          "key": "facturas/inv-001.pdf",
          "size": 245678,
          "url": "https://bucket.s3.amazonaws.com/facturas/inv-001.pdf"
        }
      ]
    }
    ```
    """
    # Sanitizar prefix
    prefix = prefix.replace("..", "")

    try:
        files = S3Service.list_files(prefix=prefix, max_keys=limit)
        return ListFilesResponse(
            count=len(files),
            prefix=prefix,
            files=[FileMetadata(**f) for f in files]
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/presigned-url", response_model=PresignedURLResponse, summary="Generar URL temporal")
def generate_presigned_url(
    object_key: str = Query(..., description="Clave del objeto en S3 (ej: 'uploads/archivo.pdf')"),
    expiration: int = Query(3600, ge=60, le=86400, description="Expiración en segundos (60-86400)")
):
    """
    Genera una URL temporal para acceder a un objeto privado en S3.

    **Uso típico:**
    ```bash
    curl "http://localhost:8000/api/v1/storage/presigned-url?object_key=uploads/doc.pdf&expiration=1800"
    ```

    **Respuesta:**
    ```json
    {
      "url": "https://bucket.s3.amazonaws.com/uploads/doc.pdf?signature=...",
      "expires_in": 1800
    }
    ```
    """
    # Sanitizar object_key
    object_key = object_key.replace("..", "")

    url = S3Service.generate_presigned_url(object_key, expiration=expiration)
    if not url:
        raise HTTPException(
            status_code=404,
            detail=f"No se pudo generar URL para el objeto: {object_key}"
        )

    return PresignedURLResponse(url=url, expires_in=expiration)


@router.delete("/delete", summary="Eliminar archivo de S3")
def delete_file(
    object_key: str = Query(..., description="Clave del objeto a eliminar")
):
    """
    Elimina un archivo de S3.

    **Uso típico:**
    ```bash
    curl -X DELETE "http://localhost:8000/api/v1/storage/delete?object_key=uploads/doc.pdf"
    ```

    **Respuesta:**
    ```json
    {
      "success": true,
      "message": "Archivo eliminado correctamente"
    }
    ```
    """
    # Sanitizar object_key
    object_key = object_key.replace("..", "")

    success = S3Service.delete_file(object_key)
    if not success:
        raise HTTPException(
            status_code=500,
            detail=f"No se pudo eliminar el archivo: {object_key}"
        )

    return {"success": True, "message": "Archivo eliminado correctamente"}
