"""
Herramientas de análisis para el agente LinkedIn Creator.

Este módulo proporciona funciones para scraping de contenido web
y extracción de transcripciones de videos de YouTube usando Jina AI.
"""

import os
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from rich.console import Console
from rich.panel import Panel

console = Console(force_terminal=True)

# Configuración Jina
JINA_BASE_URL = "https://r.jina.ai/"


def get_robust_session():
    """
    Crea una sesión HTTP blindada con reintentos automáticos.

    Returns:
        Session: Sesión de requests configurada con reintentos
    """
    session = requests.Session()
    retry = Retry(
        total=3,                # Número de intentos
        backoff_factor=1,       # Espera: 1s, 2s, 4s...
        status_forcelist=[429, 500, 502, 503, 504], # Reintentar en estos errores
        allowed_methods=["HEAD", "GET", "OPTIONS"]
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def scrape_url(url: str):
    """
    Scrapea una URL usando Jina AI con reintentos robustos.
    Corrección 401: Solo envía Authorization si existe la API KEY.
    """
    api_url = f"{JINA_BASE_URL}{url}"

    # Header base
    headers = {
        "X-Return-Format": "markdown"
    }

    # Solo agregar Auth si la llave existe y no está vacía
    jina_key = os.environ.get('JINA_API_KEY')
    if jina_key and jina_key.strip():
        headers["Authorization"] = f"Bearer {jina_key}"

    try:
        console.print(
            Panel(f"🔍 Scraping con Jina AI: {url}", title="[yellow]Scraping[/yellow]", border_style="yellow")
        )

        session = get_robust_session()
        # Timeout de 60 segundos
        response = session.get(api_url, headers=headers, timeout=60)
        response.raise_for_status()

        console.print(
            Panel(f"✅ Scraping exitoso: {len(response.text)} caracteres", title="[green]Éxito[/green]", border_style="green")
        )

        return {"success": True, "content": response.text, "title": url}
    except Exception as e:
        console.print(
            Panel(f"❌ Error en scraping: {str(e)}", title="[red]Error[/red]", border_style="red")
        )
        return {"success": False, "error": str(e)}


def extract_video_id(url: str):
    """
    Extrae ID de YouTube (Soporta formatos cortos y largos).

    Args:
        url: URL de YouTube

    Returns:
        Video ID o None si no se pudo extraer
    """
    if not url or not isinstance(url, str):
        return None

    if "youtu.be" in url:
        return url.split("/")[-1].split("?")[0]
    if "youtube.com" in url:
        return url.split("v=")[-1].split("&")[0]
    return None


def get_youtube_transcript(video_url: str, languages=["es", "en"]):
    """
    Obtiene transcripción de YouTube vía Jina AI.

    Jina AI maneja YouTube nativamente y extrae el contenido
    del video (título, descripción, subtítulos si disponibles).

    Args:
        video_url: URL del video de YouTube
        languages: Lista de idiomas (no usado en Jina, mantiene compatibilidad)

    Returns:
        Dict con:
            - success (bool): Si la operación fue exitosa
            - content (str): Contenido del video
            - video_id (str): ID del video extraído
            - error (str | None): Mensaje de error si falló
    """
    video_id = extract_video_id(video_url)

    if not video_id:
        console.print(
            Panel(f"❌ URL de YouTube inválida: {video_url}", title="[red]Error[/red]", border_style="red")
        )
        return {"success": False, "error": "No se pudo extraer el ID del video de YouTube"}

    console.print(
        Panel(f"🎬 Obteniendo contenido de YouTube\n[dim]Video ID: {video_id}[/dim]", title="[yellow]YouTube[/yellow]", border_style="yellow")
    )

    # Jina maneja YouTube nativamente, usamos la misma lógica robusta
    result = scrape_url(video_url)

    if result.get("success"):
        result["video_id"] = video_id
        result["source"] = "jina_ai"

    return result
