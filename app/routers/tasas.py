from fastapi import APIRouter
import aiohttp
import asyncio
import random
from datetime import datetime
import pytz

router = APIRouter()

# Umbrales mínimos (Filtro Anti-Basura ajustado para Chile y Perú)
FIAT_MIN_LIMITS = {
    "VES": 1500,      
    "COP": 150000,    
    "ARS": 40000,
    "CLP": 40000,     # Mínimo ~40 USD en Pesos Chilenos
    "PEN": 150        # Mínimo ~40 USD en Soles Peruanos
}

# SEMÁFORO: Límite estricto de 3 conexiones simultáneas a Binance
sem = asyncio.Semaphore(3)

async def fetch_binance_p2p(session, fiat, trade_type, pay_types):
    # La petición entra al semáforo (hace cola si ya hay 3 ejecutándose)
    async with sem:
        # JITTER: Retraso aleatorio entre 0.2 y 1.2 segundos para engañar al WAF de Binance
        await asyncio.sleep(random.uniform(0.2, 1.2))
        
        url = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        
        payload = {
            "page": 1,
            "rows": 20, 
            "payTypes": pay_types,
            "publisherType": "merchant", 
            "asset": "USDT",
            "fiat": fiat,
            "tradeType": trade_type,
            "transAmount": "" 
        }
        
        try:
            async with session.post(url, headers=headers, json=payload, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    if not data.get("data") and pay_types:
                        payload["payTypes"] = [] 
                        # Si hay un retry, metemos otro micro-retraso
                        await asyncio.sleep(random.uniform(0.5, 1.0))
                        async with session.post(url, headers=headers, json=payload, timeout=10) as retry_response:
                            if retry_response.status == 200:
                                data = await retry_response.json()

                    if data and "data" in data and len(data["data"]) > 0:
                        umbral_minimo = FIAT_MIN_LIMITS.get(fiat, 0)
                        TARGET_LOT_USDT = 1000.0  
                        
                        volumen_total_top5 = 0.0
                        anuncios_validos_top5 = 0
                        costo_acumulado = 0.0
                        usdt_acumulados = 0.0
                        
                        for ad in data["data"]:
                            precio = float(ad["adv"]["price"])
                            disp = float(ad["adv"]["surplusAmount"])
                            min_fiat = float(ad["adv"]["minSingleTransAmount"])
                            max_fiat = float(ad["adv"]["maxSingleTransAmount"])
                            
                            if max_fiat < umbral_minimo:
                                continue
                                
                            if anuncios_validos_top5 < 5:
                                volumen_total_top5 += disp
                                anuncios_validos_top5 += 1
                                
                            if usdt_acumulados < TARGET_LOT_USDT:
                                faltante_usdt = TARGET_LOT_USDT - usdt_acumulados
                                faltante_fiat = faltante_usdt * precio
                                
                                if faltante_fiat >= min_fiat or disp * precio >= min_fiat:
                                    vol_a_tomar = min(disp, faltante_usdt)
                                    costo_acumulado += (vol_a_tomar * precio)
                                    usdt_acumulados += vol_a_tomar

                        dwap_real = costo_acumulado / usdt_acumulados if usdt_acumulados > 0 else 0.0
                        return round(dwap_real, 2), round(volumen_total_top5, 2)
                
                return 0.0, 0.0
        except Exception:
            return 0.0, 0.0

@router.get("/p2p")
async def obtener_tasas():
    async with aiohttp.ClientSession() as session:
        # Añadimos CLP (Chile) y PEN (Perú) con sus bancos principales (BancoEstado y BCP)
        tasks = [
            fetch_binance_p2p(session, "VES", "SELL", ["PagoMovil"]),
            fetch_binance_p2p(session, "VES", "BUY", ["PagoMovil"]),
            fetch_binance_p2p(session, "ARS", "SELL", ["MercadoPagoNew"]),
            fetch_binance_p2p(session, "ARS", "BUY", ["MercadoPagoNew"]),
            fetch_binance_p2p(session, "COP", "SELL", ["BancolombiaSA"]),
            fetch_binance_p2p(session, "COP", "BUY", ["BancolombiaSA"]),
            fetch_binance_p2p(session, "CLP", "SELL", ["BancoEstado"]),
            fetch_binance_p2p(session, "CLP", "BUY", ["BancoEstado"]),
            fetch_binance_p2p(session, "PEN", "SELL", ["BCP"]),
            fetch_binance_p2p(session, "PEN", "BUY", ["BCP"])
        ]
        
        # Aunque lanzamos 10 tareas, el Semáforo asegura que Binance solo reciba de a 3
        resultados = await asyncio.gather(*tasks)
        zona_horaria = pytz.timezone('America/Bogota')
        
        return {
            "tasa_ves_sell": resultados[0][0], "vol_ves_sell": resultados[0][1], 
            "tasa_ves_buy": resultados[1][0],  "vol_ves_buy": resultados[1][1],
            "tasa_ars_sell": resultados[2][0], "vol_ars_sell": resultados[2][1],
            "tasa_ars_buy": resultados[3][0],  "vol_ars_buy": resultados[3][1],
            "tasa_cop_sell": resultados[4][0], "vol_cop_sell": resultados[4][1],
            "tasa_cop_buy": resultados[5][0],  "vol_cop_buy": resultados[5][1],
            
            # Nuevos datos integrados al JSON final
            "tasa_clp_sell": resultados[6][0], "vol_clp_sell": resultados[6][1],
            "tasa_clp_buy": resultados[7][0],  "vol_clp_buy": resultados[7][1],
            "tasa_pen_sell": resultados[8][0], "vol_pen_sell": resultados[8][1],
            "tasa_pen_buy": resultados[9][0],  "vol_pen_buy": resultados[9][1],
            
            "fecha_actualizacion": datetime.now(zona_horaria).strftime('%d/%m/%Y %H:%M:%S')
        }
