"""
Herramientas de media para el agente LinkedIn Creator.

Este módulo proporciona funciones para gestión de imágenes
utilizando AWS S3 para almacenamiento cloud.
"""

import os
import uuid
import base64
from typing import Optional, Dict, Any
from io import BytesIO
from rich.console import Console
from rich.panel import Panel

from app.services.aws_s3 import S3Service

console = Console(force_terminal=True)

# Configuración
S3_FOLDER = os.getenv("LINKEDIN_MEDIA_FOLDER", "linkedin_creator")


def save_generated_image(
    image_data: str | bytes,
    prompt: str,
    thread_id: str,
    file_type: str = "png"
) -> Dict[str, Any]:
    """
    Guarda una imagen generada en S3.

    Args:
        image_data: Imagen en formato base64 string o bytes crudos
        prompt: Prompt usado para generar la imagen (para metadata)
        thread_id: ID del hilo de conversación (para organizar en carpetas)
        file_type: Formato de archivo (png, jpg, webp)

    Returns:
        Dict con:
            - success (bool): Si la operación fue exitosa
            - url (str): URL pública/presignada de la imagen
            - object_key (str): Clave del objeto en S3
            - error (str | None): Mensaje de error si falló

    Examples:
        >>> result = save_generated_image(
        ...     image_data="iVBORw0KGgoAAAANSUhEUg...",
        ...     prompt="Un gato en el espacio",
        ...     thread_id="thread-123"
        ... )
        >>> print(result["url"])
    """
    try:
        # Generar nombre único
        file_id = str(uuid.uuid4())[:8]
        extension = file_type.lower().lstrip(".")
        filename = f"{thread_id}_{file_id}.{extension}"

        # Construir object key
        object_key = f"{S3_FOLDER}/{thread_id}/{filename}"

        console.print(
            Panel(
                f"📁 Guardando imagen en S3\n[dim]Carpeta: {object_key}[/dim]",
                title="[magenta]LinkedIn Creator[/magenta]",
                border_style="magenta"
            )
        )

        # Decodificar imagen si viene en base64
        if isinstance(image_data, str):
            try:
                # Remover header si existe (data:image/png;base64,...)
                if "," in image_data:
                    image_data = image_data.split(",", 1)[1]
                image_bytes = base64.b64decode(image_data)
            except Exception as e:
                return {
                    "success": False,
                    "error": f"Error decodificando base64: {str(e)}",
                    "object_key": object_key
                }
        else:
            image_bytes = image_data

        # Subir a S3 usando put_object directamente (más rápido que UploadFile)
        import boto3
        from app.services.aws_s3 import _get_s3_client, S3_BUCKET_NAME

        if not S3_BUCKET_NAME:
            return {
                "success": False,
                "error": "S3_BUCKET_NAME no configurado",
                "object_key": object_key
            }

        client = _get_s3_client()

        # Determinar Content-Type
        content_type_map = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "webp": "image/webp",
            "gif": "image/gif"
        }
        content_type = content_type_map.get(extension, "image/png")

        # Subir a S3
        client.put_object(
            Bucket=S3_BUCKET_NAME,
            Key=object_key,
            Body=image_bytes,
            ContentType=content_type,
            # Metadata para tracking
            Metadata={
                "prompt": prompt[:500],  # Limitar metadata
                "thread_id": thread_id,
                "generated_by": "linkedin_creator_agent"
            }
        )

        # Generar URL presignada (válida por 7 días)
        presigned_url = S3Service.generate_presigned_url(
            object_key=object_key,
            expiration=7 * 24 * 3600
        )

        console.print(
            Panel(
                f"✅ Imagen guardada exitosamente\n[green]{object_key}[/green]\n[dim]URL válida por 7 días[/dim]",
                title="[green]Éxito[/green]",
                border_style="green"
            )
        )

        return {
            "success": True,
            "url": presigned_url,
            "object_key": object_key,
            "filename": filename,
            "bucket": S3_BUCKET_NAME,
            "content_type": content_type
        }

    except Exception as e:
        console.print(
            Panel(
                f"❌ [red]Error guardando imagen:[/red] {str(e)}",
                title="[red]Error S3[/red]",
                border_style="red"
            )
        )
        return {
            "success": False,
            "error": str(e),
            "object_key": object_key if 'object_key' in locals() else None
        }


def list_thread_images(thread_id: str) -> Dict[str, Any]:
    """
    Lista todas las imágenes generadas para un thread.

    Args:
        thread_id: ID del hilo de conversación

    Returns:
        Dict con success y lista de imágenes (url, filename, etc)
    """
    try:
        prefix = f"{S3_FOLDER}/{thread_id}/"
        files = S3Service.list_files(prefix=prefix, max_keys=50)

        # Filtrar solo imágenes
        image_files = [
            f for f in files
            if f["key"].lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))
        ]

        return {
            "success": True,
            "images": image_files,
            "count": len(image_files),
            "thread_id": thread_id
        }

    except Exception as e:
        console.print(
            Panel(
                f"❌ [red]Error listando imágenes:[/red] {str(e)}",
                title="[red]Error S3[/red]",
                border_style="red"
            )
        )
        return {
            "success": False,
            "error": str(e),
            "images": []
        }


def delete_image(object_key: str) -> Dict[str, Any]:
    """
    Elimina una imagen de S3.

    Args:
        object_key: Clave del objeto en S3

    Returns:
        Dict con success y mensaje
    """
    try:
        deleted = S3Service.delete_file(object_key)

        if deleted:
            console.print(
                Panel(
                    f"🗑️ Imagen eliminada: {object_key}",
                    title="[yellow]S3[/yellow]",
                    border_style="yellow"
                )
            )
            return {"success": True, "object_key": object_key}
        else:
            return {
                "success": False,
                "error": "No se pudo eliminar la imagen",
                "object_key": object_key
            }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "object_key": object_key
        }


def generate_image_prompt(
    topic: str,
    style: str = "professional",
    platform: str = "linkedin"
) -> str:
    """
    Genera un prompt optimizado para crear imágenes.

    Args:
        topic: Tema principal de la imagen
        style: Estilo visual (professional, creative, minimalist, etc)
        platform: Plataforma de destino (linkedin, twitter, instagram)

    Returns:
        Prompt optimizado para generación de imágenes
    """
    style_modifiers = {
        "professional": "clean, corporate, minimalist, business-oriented",
        "creative": "vibrant, colorful, artistic, eye-catching",
        "minimalist": "simple, clean, white space, elegant",
        "tech": "modern, futuristic, tech-oriented, blue tones",
        "nature": "organic, green, natural lighting, calming"
    }

    platform_specs = {
        "linkedin": "1200x627 aspect ratio, no text overlay, professional",
        "twitter": "1200x675 aspect ratio, can include text",
        "instagram": "1080x1080 square format, visually striking"
    }

    modifier = style_modifiers.get(style, style_modifiers["professional"])
    platform_spec = platform_specs.get(platform, platform_specs["linkedin"])

    return f"Professional image about {topic}. Style: {modifier}. Format: {platform_spec}. High quality, 4K resolution."
