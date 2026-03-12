"""
Servicio AWS S3 para gestión de archivos en la nube.

Este servicio encapsula todas las operaciones con S3:
- Subida de archivos
- Descarga desde URL y subida a S3
- Generación de URLs presignadas
- Listado de objetos

Las credenciales se obtienen de variables de entorno o del rol IAM del contenedor.
"""

import os
import uuid
import requests
from typing import List, Optional, Dict, Any
import boto3
from botocore.exceptions import ClientError, BotoCoreError
from fastapi import UploadFile, HTTPException

# Configuración desde variables de entorno
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")
S3_REGION = os.getenv("S3_REGION", "us-east-1")
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL")  # Para uso con MinIO u otros S3-compatible

# Cliente S3 (singleton)
_s3_client = None


def _get_s3_client():
    """
    Obtiene o crea el cliente S3 de forma lazy.

    Las credenciales se inyectan automáticamente desde:
    - Variables de entorno (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY)
    - Rol IAM (cuando corre en ECS/EKS)
    - Archivo ~/.aws/credentials (desarrollo local)
    """
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client(
            "s3",
            region_name=S3_REGION,
            endpoint_url=S3_ENDPOINT_URL,
        )
    return _s3_client


class S3Service:
    """
    Servicio estático para operaciones S3.

    Uso:
        from app.services import S3Service

        # Subir archivo
        url = await S3Service.upload_file(file, folder="uploads")

        # Generar URL temporal
        url = S3Service.generate_presigned_url("archivos/doc.pdf")

        # Listar archivos
        files = S3Service.list_files("uploads/")
    """

    @staticmethod
    async def upload_file(
        file: UploadFile,
        folder: str = "uploads",
        custom_filename: Optional[str] = None
    ) -> str:
        """
        Sube un archivo a S3 y retorna la URL pública.

        Args:
            file: Archivo FastAPI (UploadFile)
            folder: Carpeta de destino en S3
            custom_filename: Nombre personalizado (opcional, por defecto usa UUID)

        Returns:
            URL completa del archivo en S3

        Raises:
            HTTPException: Si falla la subida
        """
        if not S3_BUCKET_NAME:
            raise ValueError("S3_BUCKET_NAME no está configurado en variables de entorno")

        try:
            # Generar nombre único (o usar personalizado)
            file_extension = file.filename.split(".")[-1] if "." in file.filename else ""
            filename = custom_filename or f"{uuid.uuid4()}.{file_extension}"

            # Construir object key: folder/filename.ext
            object_key = f"{folder.rstrip('/')}/{filename}" if folder else filename

            # Leer contenido del archivo
            file_content = await file.read()

            # Subir a S3
            client = _get_s3_client()
            client.put_object(
                Bucket=S3_BUCKET_NAME,
                Key=object_key,
                Body=file_content,
                ContentType=file.content_type or "application/octet-stream",
            )

            # Retornar URL pública (ajusta según tu proveedor S3)
            if S3_ENDPOINT_URL:
                # MinIO u otro S3-compatible
                base_url = S3_ENDPOINT_URL.replace("http://", "").replace("https://", "")
                public_url = f"http://{S3_BUCKET_NAME}.{base_url}/{object_key}"
            else:
                # AWS S3 nativo
                public_url = f"https://{S3_BUCKET_NAME}.s3.{S3_REGION}.amazonaws.com/{object_key}"

            return public_url

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_message = e.response.get("Error", {}).get("Message", str(e))
            raise HTTPException(
                status_code=500,
                detail=f"Error S3 [{error_code}]: {error_message}"
            )
        except BotoCoreError as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error de conexión con S3: {str(e)}"
            )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error inesperado al subir archivo: {str(e)}"
            )

    @staticmethod
    def generate_presigned_url(
        object_key: str,
        expiration: int = 3600
    ) -> Optional[str]:
        """
        Genera una URL temporal para acceder a un objeto privado.

        Args:
            object_key: Clave del objeto en S3 (ej: "uploads/doc.pdf")
            expiration: Tiempo de expiración en segundos (default: 1 hora)

        Returns:
            URL presignada o None si falla

        Example:
            url = S3Service.generate_presigned_url("uploads/archivo.pdf", expiration=1800)
            # url válida por 30 minutos
        """
        if not S3_BUCKET_NAME:
            raise ValueError("S3_BUCKET_NAME no está configurado en variables de entorno")

        try:
            client = _get_s3_client()
            url = client.generate_presigned_url(
                "get_object",
                Params={"Bucket": S3_BUCKET_NAME, "Key": object_key},
                ExpiresIn=expiration,
            )
            return url
        except (ClientError, BotoCoreError) as e:
            print(f"Error generando URL presignada: {str(e)}")
            return None

    @staticmethod
    def list_files(prefix: str = "", max_keys: int = 100) -> List[dict]:
        """
        Lista objetos en el bucket con un prefijo dado.

        Args:
            prefix: Prefijo para filtrar (ej: "uploads/", "documents/invoices/")
            max_keys: Máximo número de resultados

        Returns:
            Lista de diccionarios con: key, size, last_modified, url

        Example:
            files = S3Service.list_files("uploads/")
            for f in files:
                print(f"{f['key']} - {f['size']} bytes")
        """
        if not S3_BUCKET_NAME:
            raise ValueError("S3_BUCKET_NAME no está configurado en variables de entorno")

        try:
            client = _get_s3_client()
            response = client.list_objects_v2(
                Bucket=S3_BUCKET_NAME,
                Prefix=prefix,
                MaxKeys=max_keys
            )

            files = []
            for obj in response.get("Contents", []):
                files.append({
                    "key": obj["Key"],
                    "size": obj["Size"],
                    "last_modified": obj["LastModified"],
                    "url": f"https://{S3_BUCKET_NAME}.s3.{S3_REGION}.amazonaws.com/{obj['Key']}"
                })

            return files

        except (ClientError, BotoCoreError) as e:
            print(f"Error listando archivos: {str(e)}")
            return []

    @staticmethod
    def delete_file(object_key: str) -> bool:
        """
        Elimina un objeto del bucket.

        Args:
            object_key: Clave del objeto a eliminar

        Returns:
            True si se eliminó correctamente, False en caso contrario
        """
        if not S3_BUCKET_NAME:
            raise ValueError("S3_BUCKET_NAME no está configurado en variables de entorno")

        try:
            client = _get_s3_client()
            client.delete_object(Bucket=S3_BUCKET_NAME, Key=object_key)
            return True
        except (ClientError, BotoCoreError) as e:
            print(f"Error eliminando archivo: {str(e)}")
            return False

    @staticmethod
    def upload_file_bytes(
        file_bytes: bytes,
        folder: str = "uploads",
        custom_filename: Optional[str] = None,
        content_type: str = "image/jpeg"
    ) -> Dict[str, Any]:
        """
        Sube datos binarios directamente a S3.

        Ideal para persistir imágenes generadas por servicios cloud que devuelven
        los datos binarios directamente (ej: Google Imagen 3).

        Args:
            file_bytes: Datos binarios del archivo
            folder: Carpeta de destino en S3 (default: "uploads")
            custom_filename: Nombre personalizado (opcional, por defecto usa UUID)
            content_type: Tipo MIME del archivo (default: "image/jpeg")

        Returns:
            Diccionario con:
                - success (bool): Si la operación fue exitosa
                - url (str): URL pública del archivo en S3
                - object_key (str): Clave del objeto en S3
                - error (str | None): Mensaje de error si falló

        Examples:
            result = S3Service.upload_file_bytes(
                file_bytes=image_data,
                folder="linkedin_creator/images",
                custom_filename="my_image.jpg"
            )
        """
        if not S3_BUCKET_NAME:
            raise ValueError("S3_BUCKET_NAME no está configurado en variables de entorno")

        try:
            # 1. Generar nombre único
            file_extension = custom_filename.split(".")[-1] if custom_filename and "." in custom_filename else "jpg"
            filename = custom_filename or f"{uuid.uuid4()}.{file_extension}"

            # 2. Construir object key
            object_key = f"{folder.rstrip('/')}/{filename}" if folder else filename

            # 3. Subir a S3
            print(f"📤 [S3] Subiendo bytes a S3: {object_key}")
            client = _get_s3_client()
            client.put_object(
                Bucket=S3_BUCKET_NAME,
                Key=object_key,
                Body=file_bytes,
                ContentType=content_type,
            )

            # 4. Construir URL pública
            if S3_ENDPOINT_URL:
                # MinIO u otro S3-compatible
                base_url = S3_ENDPOINT_URL.replace("http://", "").replace("https://", "")
                public_url = f"http://{S3_BUCKET_NAME}.{base_url}/{object_key}"
            else:
                # AWS S3 nativo
                public_url = f"https://{S3_BUCKET_NAME}.s3.{S3_REGION}.amazonaws.com/{object_key}"

            print(f"✅ [S3] Archivo persistido: {public_url}")

            return {
                "success": True,
                "url": public_url,
                "object_key": object_key,
                "bucket": S3_BUCKET_NAME,
                "size": len(file_bytes),
                "content_type": content_type
            }

        except (ClientError, BotoCoreError) as e:
            return {
                "success": False,
                "error": f"Error S3: {str(e)}"
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Error inesperado: {str(e)}"
            }

    @staticmethod
    def upload_from_url(
        url: str,
        folder: str = "generated_images",
        custom_filename: Optional[str] = None,
        content_type: str = "image/jpeg"
    ) -> Dict[str, Any]:
        """
        Descarga un archivo desde una URL y lo sube a S3.

        Ideal para persistir imágenes generadas por servicios cloud (ej: Alibaba Wanx)
        que devuelven URLs temporales.

        Args:
            url: URL del archivo a descargar
            folder: Carpeta de destino en S3 (default: "generated_images")
            custom_filename: Nombre personalizado (opcional, por defecto usa UUID)
            content_type: Tipo MIME del archivo (default: "image/jpeg")

        Returns:
            Diccionario con:
                - success (bool): Si la operación fue exitosa
                - url (str): URL pública del archivo en S3
                - object_key (str): Clave del objeto en S3
                - error (str | None): Mensaje de error si falló

        Raises:
            ValueError: Si S3_BUCKET_NAME no está configurado

        Examples:
            # Persistir imagen generada por Alibaba Wanx
            result = S3Service.upload_from_url(
                url="https://temp-url.com/image.jpg",
                folder="linkedin_creator/images"
            )
            if result["success"]:
                print(f"Imagen persistida: {result['url']}")
        """
        if not S3_BUCKET_NAME:
            raise ValueError("S3_BUCKET_NAME no está configurado en variables de entorno")

        try:
            # 1. Descargar archivo desde URL
            print(f"📥 [S3] Descargando desde: {url[:80]}...")
            response = requests.get(url, timeout=30)

            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"Error descargando archivo: HTTP {response.status_code}",
                    "url": url
                }

            file_content = response.content

            # 2. Generar nombre único
            file_extension = custom_filename.split(".")[-1] if custom_filename and "." in custom_filename else "jpg"
            filename = custom_filename or f"{uuid.uuid4()}.{file_extension}"

            # 3. Construir object key
            object_key = f"{folder.rstrip('/')}/{filename}" if folder else filename

            # 4. Subir a S3
            print(f"📤 [S3] Subiendo a S3: {object_key}")
            client = _get_s3_client()
            client.put_object(
                Bucket=S3_BUCKET_NAME,
                Key=object_key,
                Body=file_content,
                ContentType=content_type,
            )

            # 5. Construir URL pública
            if S3_ENDPOINT_URL:
                # MinIO u otro S3-compatible
                base_url = S3_ENDPOINT_URL.replace("http://", "").replace("https://", "")
                public_url = f"http://{S3_BUCKET_NAME}.{base_url}/{object_key}"
            else:
                # AWS S3 nativo
                public_url = f"https://{S3_BUCKET_NAME}.s3.{S3_REGION}.amazonaws.com/{object_key}"

            print(f"✅ [S3] Archivo persistido: {public_url}")

            return {
                "success": True,
                "url": public_url,
                "object_key": object_key,
                "bucket": S3_BUCKET_NAME,
                "size": len(file_content),
                "content_type": content_type
            }

        except requests.RequestException as e:
            return {
                "success": False,
                "error": f"Error de red descargando archivo: {str(e)}",
                "url": url
            }
        except (ClientError, BotoCoreError) as e:
            return {
                "success": False,
                "error": f"Error S3: {str(e)}",
                "url": url
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Error inesperado: {str(e)}",
                "url": url
            }
