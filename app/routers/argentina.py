from fastapi import APIRouter
import aiohttp
from bs4 import BeautifulSoup
from datetime import datetime
import pytz

router = APIRouter()

@router.get("/blue")
async def extraer_argentina():
    url = "https://www.valordolarblue.com.ar/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=15) as response:
                html = await response.text()
                soup = BeautifulSoup(html, 'html.parser')
                datos = {}

                # 1. Extraer Dólar Blue
                blue_div = soup.find('div', class_='dolar_blue')
                if blue_div:
                    valores = blue_div.find_all('div', class_='value')
                    if len(valores) >= 2:
                        # Limpiamos el punto de los miles y cambiamos posible coma por punto decimal
                        compra_str = valores[0].find('strong').text.replace('.', '').replace(',', '.')
                        venta_str = valores[1].find('strong').text.replace('.', '').replace(',', '.')
                        
                        datos['blue_compra'] = float(compra_str)
                        datos['blue_venta'] = float(venta_str)

                # 2. Extraer Dólar Oficial
                oficial_div = soup.find('div', class_='dolar_oficial')
                if oficial_div:
                    valores = oficial_div.find_all('div', class_='value')
                    if len(valores) >= 2:
                        compra_str = valores[0].find('strong').text.replace('.', '').replace(',', '.')
                        venta_str = valores[1].find('strong').text.replace('.', '').replace(',', '.')
                        
                        datos['oficial_compra'] = float(compra_str)
                        datos['oficial_venta'] = float(venta_str)

                # Usamos la zona horaria de Buenos Aires
                zona_horaria = pytz.timezone('America/Bogota')
                datos["fecha_consulta"] = datetime.now(zona_horaria).strftime('%d/%m/%Y %H:%M:%S')
                
                if "blue_compra" not in datos:
                    datos["debug"] = "No se encontraron los divs de precios en el HTML."
                    
                return datos

    except Exception as e:
        return {"error": str(e)}
