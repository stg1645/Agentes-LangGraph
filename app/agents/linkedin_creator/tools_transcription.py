"""
Herramientas de transcripción para LinkedIn Creator.

ESTRATEGIA EXTERNA: Jina Reader API
- Evita bloqueos de IP del VPS
- No requiere descargas locales
- Procesamiento via proxy externo
"""

import requests
import logging
import re
from typing import Dict, Any

logger = logging.getLogger(__name__)


def transcribe_video(url: str, language: str = "es", **kwargs) -> Dict[str, Any]:
    """
    Usa Jina Reader API para obtener el contenido del video sin descargar nada localmente.
    Esto evita todos los bloqueos de IP/Cookies del VPS.
    """
    print(f"🚀 [Jina AI] Procesando video: {url}")

    try:
        # Jina Reader convierte cualquier URL en Markdown limpio para LLMs
        # Simplemente prefijamos la URL con https://r.jina.ai/
        jina_url = f"https://r.jina.ai/{url}"

        headers = {
            "Accept": "application/json",
            "X-No-Cache": "true"
        }

        response = requests.get(jina_url, headers=headers, timeout=20)

        if response.status_code != 200:
            raise Exception(f"Jina API error: {response.status_code} - {response.text}")

        data = response.json()

        # Jina devuelve el contenido en 'data' -> 'content' (Markdown)
        full_text = data.get('data', {}).get('content', '')

        if not full_text or len(full_text) < 50:
            raise Exception("Jina no pudo extraer suficiente texto del video.")

        # Limpieza básica: A veces Jina trae menús o footers, pero para el LLM suele servir
        print(f"✅ ¡Éxito! Texto extraído vía Jina ({len(full_text)} caracteres)")

        return {
            "success": True,
            "content": full_text,
            "transcription": full_text,
            "source": "jina_reader_api"
        }

    except Exception as e:
        print(f"❌ Error Jina AI: {str(e)}")
        return {
            "success": False,
            "error": f"Fallo externo: {str(e)}"
        }


def transcribe_local_audio(file_path: str, language: str = "auto") -> Dict[str, Any]:
    """
    Placeholder no implementado. Solo usar URLs de YouTube.
    """
    return {
        "success": False,
        "error": "Transcripción local no implementada. Use URLs de YouTube."
    }
