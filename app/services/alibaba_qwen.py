"""
Servicio Alibaba Cloud DashScope (Qwen AI Models).

Este servicio encapsula todas las operaciones con la API de DashScope:
- Modelos de lenguaje (LLM): qwen-max, qwen-plus, qwen-turbo
- Modelos de visión: qwen-vl-max, qwen-vl-plus
- Generación de imágenes: qwen-image-plus-2026-01-09 (Qwen Image Plus)
- Audio: paraformer-v1 (ASR), cosyvoice-v1 (TTS)

Las credenciales se obtienen de variables de entorno (DASHSCOPE_API_KEY).
Documentación: https://dashscope.aliyun.com/
"""

import os
from typing import Optional, Dict, Any, List
from pathlib import Path
from http import HTTPStatus
import dashscope
from dashscope import Generation
from dashscope.audio.asr import Recognition

# Configuración desde variables de entorno
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY")

# --- AGREGA ESTO AQUÍ ---
# Forzar endpoint internacional (Singapur) porque tu cuenta es de fuera de China
dashscope.base_http_api_url = "https://dashscope-intl.aliyuncs.com/api/v1"

if DASHSCOPE_API_KEY:
    dashscope.api_key = os.getenv("DASHSCOPE_API_KEY")


class QwenService:
    """
    Servicio estático para operaciones con modelos Qwen de Alibaba Cloud.

    Uso:
        from app.services.alibaba_qwen import QwenService

        # Llamada básica
        result = QwenService.call_model("qwen-max", "Hola, ¿quién eres?")

        # Con parámetros adicionales
        result = QwenService.call_model(
            model="qwen-turbo",
            prompt="Clasifica este texto",
            parameters={"temperature": 0.1, "top_p": 0.8}
        )
    """

    @staticmethod
    def call_model(
        model: str,
        prompt: str,
        parameters: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Invoca un modelo de DashScope con el prompt proporcionado.

        Args:
            model: ID del modelo (ej: 'qwen-max', 'qwen-vl-plus', 'wanx-v1')
            prompt: Texto de entrada para el modelo
            parameters: Parámetros adicionales del modelo (temperature, top_p, etc.)
            **kwargs: Parámetros adicionales para la API (result_format, stream, etc.)

        Returns:
            Diccionario con la respuesta del modelo:
            {
                "status_code": 200,
                "request_id": "str",
                "output": {"text": "...", "choices": [...]},
                "usage": {"input_tokens": 10, "output_tokens": 20}
            }

        Raises:
            ValueError: Si la API key no está configurada o falla la llamada
            Exception: Si hay errores de red o del servicio

        Examples:
            # LLM básico
            result = QwenService.call_model("qwen-max", "Explica la relatividad")
            print(result["output"]["text"])

            # Control creatividad
            result = QwenService.call_model(
                "qwen-plus",
                "Escribe un poema",
                parameters={"temperature": 0.9, "top_p": 0.95}
            )

            # Semilla para reproducibilidad
            result = QwenService.call_model(
                "qwen-turbo",
                "Genera un número aleatorio",
                parameters={"seed": 42}
            )

            # Multimodal (visión)
            result = QwenService.call_model(
                "qwen-vl-max",
                "Describe esta imagen",
                **{"image": "https://example.com/image.jpg"}
            )
        """
        if not DASHSCOPE_API_KEY:
            raise ValueError(
                "DASHSCOPE_API_KEY no está configurada. "
                "Configúrala en las variables de entorno."
            )

        # Parámetros base
        if parameters is None:
            parameters = {}

        # Combinar parámetros explícitos con kwargs adicionales
        api_params = {
            "model": model,
            "prompt": prompt,
            **parameters,
            **kwargs
        }

        try:
            # Llamada síncrona a la API
            response = Generation.call(**api_params)

            # Verificar status code HTTP
            if response.status_code != 200:
                error_msg = (
                    f"DashScope API error: HTTP {response.status_code}"
                )
                if hasattr(response, 'message') and response.message:
                    error_msg += f" - {response.message}"
                if hasattr(response, 'code') and response.code:
                    error_msg += f" (Code: {response.code})"
                raise ValueError(error_msg)

            # Retornar respuesta como diccionario
            # La respuesta de DashScope es un objeto con atributos
            return {
                "status_code": response.status_code,
                "request_id": response.request_id,
                "output": response.output if hasattr(response, 'output') else None,
                "usage": response.usage if hasattr(response, 'usage') else None,
            }

        except ValueError:
            # Re-raise ValueError con mensaje personalizado
            raise

        except Exception as e:
            # Errores de red, timeout, etc.
            raise ValueError(
                f"Error invocando modelo {model}: {str(e)}"
            )

    @staticmethod
    def call_model_async(
        model: str,
        prompt: str,
        parameters: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> str:
        """
        Invoca un modelo en modo asíncrono (no espera respuesta completa).

        Útil para tareas en background donde no necesitas la respuesta inmediatamente.

        Args:
            model: ID del modelo
            prompt: Texto de entrada
            parameters: Parámetros del modelo
            **kwargs: Parámetros adicionales

        Returns:
            request_id: ID de la solicitud para rastrear posteriormente

        Raises:
            ValueError: Si falla la invocación
        """
        if not DASHSCOPE_API_KEY:
            raise ValueError("DASHSCOPE_API_KEY no está configurada")

        if parameters is None:
            parameters = {}

        api_params = {
            "model": model,
            "prompt": prompt,
            **parameters,
            **kwargs
        }

        try:
            # Llamada asíncrona
            response = Generation.call_async(**api_params)

            if response.status_code != 200:
                raise ValueError(f"Error en llamada asíncrona: HTTP {response.status_code}")

            return response.request_id

        except Exception as e:
            raise ValueError(f"Error en llamada asíncrona: {str(e)}")

    @staticmethod
    def get_models_list() -> List[str]:
        """
        Retorna la lista de modelos disponibles organizados por categoría.

        Returns:
            Lista de model IDs disponibles
        """
        return [
            # LLM - Razonamiento y Chat
            "qwen-max",
            "qwen-plus",
            "qwen-turbo",

            # Visión Multimodal
            "qwen-vl-max",
            "qwen-vl-plus",

            # Generación de Imágenes (Wanx / Tongyi Wanxiang)
            "wanx-v1",

            # Audio
            "paraformer-v1",  # ASR
            "cosyvoice-v1",   # TTS
        ]

    @staticmethod
    def get_image_models_list() -> List[str]:
        """
        Retorna la lista de modelos específicos para generación de imágenes.

        Returns:
            Lista de model IDs de generación de imágenes
        """
        return [
            "qwen-image-plus",              # Modelo principal de imágenes (alias estable)
            "wanx-v1",                      # Modelo alternativo (Tongyi Wanxiang)
        ]

    @staticmethod
    def transcribe_audio(
        file_path: str,
        model: str = "paraformer-v1",
        language: str = "auto",
        format: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Transcribe un archivo de audio usando el modelo Paraformer (ASR).

        Args:
            file_path: Ruta local al archivo de audio (mp3, wav, m4a, flac, etc.)
            model: Modelo ASR a usar (por defecto 'paraformer-v1')
            language: Código de idioma ('auto', 'zh', 'en', 'es', etc.)
            format: Formato del audio (mp3, wav, etc). Si es None, se detecta desde file_path

        Returns:
            Diccionario con:
                - success (bool): Si la transcripción fue exitosa
                - text (str): Texto transcrito
                - duration (float): Duración del audio en segundos
                - request_id (str): ID de la solicitud
                - error (str | None): Mensaje de error si falló

        Raises:
            ValueError: Si el archivo no existe o falla la transcripción
            FileNotFoundError: Si el archivo no existe

        Examples:
            # Transcribir archivo local
            result = QwenService.transcribe_audio("/tmp/audio.mp3")
            print(result["text"])

            # Con idioma específico
            result = QwenService.transcribe_audio(
                file_path="/tmp/español.wav",
                language="es"
            )
        """
        if not DASHSCOPE_API_KEY:
            raise ValueError(
                "DASHSCOPE_API_KEY no está configurada. "
                "Configúrala en las variables de entorno."
            )

        # Verificar que el archivo existe
        audio_path = Path(file_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Archivo no encontrado: {file_path}")

        # Detectar formato desde extensión si no se especifica
        if format is None:
            format = audio_path.suffix.lstrip(".").lower()

        # Mapear formatos comunes
        format_map = {
            "mp3": "mp3",
            "wav": "wav",
            "m4a": "m4a",
            "flac": "flac",
            "aac": "aac",
            "ogg": "ogg",
            "opus": "opus",
            "amr": "amr",
            "mp4": "mp4",  # Contenedor de audio
        }

        if format not in format_map:
            # Usar formato genérico si no está en el mapa
            detected_format = format
        else:
            detected_format = format_map.get(format, format)

        try:
            # Crear reconocimiento de audio
            recognition = Recognition(
                model=model,
                format=detected_format,
                sample_rate=16000,  # DashScope recomienda 16kHz
                language_hints=[language] if language != "auto" else []
            )

            # Llamar API de reconocimiento
            response = recognition.call(file_path=file_path)

            # Verificar respuesta
            if response.status_code != 200:
                error_msg = f"DashScope ASR error: HTTP {response.status_code}"
                if hasattr(response, 'message') and response.message:
                    error_msg += f" - {response.message}"
                raise ValueError(error_msg)

            # Extraer resultado de transcripción
            output = response.output if hasattr(response, 'output') else None

            if output and hasattr(output, 'sentences') and output.sentences:
                # Unificar todas las oraciones
                full_text = " ".join([
                    sentence.text for sentence in output.sentences
                    if hasattr(sentence, 'text')
                ])
                duration = sum([
                    sentence.begin_time + sentence.sentence_time
                    for sentence in output.sentences
                    if hasattr(sentence, 'begin_time') and hasattr(sentence, 'sentence_time')
                ]) if output.sentences else 0.0
            else:
                # Respuesta alternativa (formato simple)
                full_text = str(output) if output else ""
                duration = 0.0

            return {
                "status_code": response.status_code,
                "request_id": response.request_id if hasattr(response, 'request_id') else "",
                "success": True,
                "text": full_text,
                "duration": duration,
                "language": language,
                "model": model
            }

        except ValueError:
            # Re-raise ValueError con mensaje personalizado
            raise
        except Exception as e:
            raise ValueError(
                f"Error transcribiendo audio con {model}: {str(e)}"
            )

    @staticmethod
    def health_check() -> Dict[str, Any]:
        """
        Verifica que el servicio esté configurado correctamente.

        Returns:
            Diccionario con estado del servicio
        """
        return {
            "status": "healthy" if DASHSCOPE_API_KEY else "unconfigured",
            "service": "Alibaba Cloud DashScope",
            "api_key_configured": bool(DASHSCOPE_API_KEY),
            "available_models": QwenService.get_models_list()
        }

    @staticmethod
    def generate_image(
        prompt: str,
        model: str = "qwen-image-plus",
        size: str = "1024*1024",
        n: int = 1
    ) -> Dict[str, Any]:
        """
        Genera imagen usando Alibaba Cloud Qwen Image Plus.

        Modelo por defecto: qwen-image-plus (alias estable)

        Args:
            prompt: Descripción textual de la imagen (en inglés para mejores resultados)
            model: Modelo a usar (default: "qwen-image-plus")
            size: Tamaño de la imagen en formato "WIDTH*HEIGHT" (ej: "1024*1024", "1920*1080")
            n: Número de imágenes a generar (default: 1)

        Returns:
            Diccionario con:
                - success (bool): Si la generación fue exitosa
                - url (str): URL temporal de la imagen generada por Alibaba
                - provider (str): "alibaba_qwen_plus"
                - error (str | None): Mensaje de error si falló

        Examples:
            # Generación básica
            result = QwenService.generate_image(
                "Professional workspace with laptop and coffee, cinematic lighting"
            )
            if result["success"]:
                print(f"Imagen generada: {result['url']}")
        """
        if not DASHSCOPE_API_KEY:
            raise ValueError(
                "DASHSCOPE_API_KEY no está configurada. "
                "Configúrala en las variables de entorno."
            )

        print(f"🎨 [Qwen Image Plus] Generando con modelo {model} (Endpoint Intl): {prompt[:50]}...")

        try:
            from dashscope import ImageSynthesis

            rsp = ImageSynthesis.call(
                model=model,
                prompt=prompt,
                n=n,
                size=size
            )

            if rsp.status_code == HTTPStatus.OK:
                if hasattr(rsp.output, 'results') and rsp.output.results:
                    result_url = rsp.output.results[0].url
                    print(f"✅ [Qwen Image Plus] Imagen generada: {result_url}")
                    return {
                        "success": True,
                        "url": result_url,
                        "provider": "alibaba_qwen_plus"
                    }

            error_msg = f"Code: {rsp.code}, Message: {rsp.message}"
            print(f"❌ [Qwen Image Plus] Error: {error_msg}")
            return {"success": False, "error": error_msg}

        except Exception as e:
            print(f"❌ [Qwen Image Plus] Excepción: {str(e)}")
            return {"success": False, "error": str(e)}
