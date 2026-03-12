from fastapi import APIRouter
import aiohttp
from bs4 import BeautifulSoup
from datetime import datetime
import pytz
import re

router = APIRouter()

@router.get("/vzla")
async def extraer_monitor():
    url = "https://www.monitordedivisavenezuela.com/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=15) as response:
                html = await response.text()
                datos = {}

                # TÉCNICA 1: El Francotirador (Extraer directo del JSON de Next.js)
                # Buscamos el patrón exacto: "bcv":407.38 o "parallel":584.49
                bcv_match = re.search(r'\\?"bcv\\?"\s*:\s*([\d\.]+)', html)
                para_match = re.search(r'\\?"parallel\\?"\s*:\s*([\d\.]+)', html)
                
                if bcv_match:
                    datos["tasa_bcv"] = float(bcv_match.group(1))
                if para_match:
                    datos["tasa_paralelo"] = float(para_match.group(1))

                # TÉCNICA 2: El Plan B (Por si algún día borran el JSON)
                if len(datos) < 2:
                    soup = BeautifulSoup(html, 'html.parser')
                    texto_limpio = soup.get_text(separator=" ")
                    
                    # Buscamos el título y el número con PUNTO que le sigue
                    bcv_txt = re.search(r'Tasa BCV[^\d]*(\d+\.\d+)', texto_limpio, re.IGNORECASE)
                    para_txt = re.search(r'Tasa USDT/VES[^\d]*(\d+\.\d+)', texto_limpio, re.IGNORECASE)
                    
                    if bcv_txt and "tasa_bcv" not in datos:
                        datos["tasa_bcv"] = float(bcv_txt.group(1))
                    if para_txt and "tasa_paralelo" not in datos:
                        datos["tasa_paralelo"] = float(para_txt.group(1))

                zona_horaria = pytz.timezone('America/Bogota')
                datos["fecha_consulta"] = datetime.now(zona_horaria).strftime('%d/%m/%Y %H:%M:%S')
                
                # Control de errores si el sitio de verdad se cae
                if "tasa_bcv" not in datos:
                    datos["debug"] = "Se conectó, pero el formato de la web cambió por completo."
                    
                return datos

    except Exception as e:
        return {"error": str(e)}
