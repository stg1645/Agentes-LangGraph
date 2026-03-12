import os
import base64
import time
import psycopg
from psycopg.rows import dict_row
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

# --- CONFIGURACIÓN ---
VISION_MODEL = "google/gemini-2.5-flash"
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
DB_URI = "postgresql://chatwoot:1645@chatwoot-postgres:5432/chatwoot"

llm_vision = ChatOpenAI(
    model=VISION_MODEL,
    openai_api_key=LLM_API_KEY,
    openai_api_base="https://openrouter.ai/api/v1",
    temperature=0,
    max_tokens=500
)

class AccountingAgent:
    
    def _get_db_connection(self):
        return psycopg.connect(DB_URI, row_factory=dict_row)

    def _get_config_value(self, conn, key: str, default: str) -> str:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS configuracion (
                clave VARCHAR(50) PRIMARY KEY,
                valor TEXT NOT NULL
            );
        """)
        res = conn.execute("SELECT valor FROM configuracion WHERE clave = %s", (key,)).fetchone()
        return res['valor'] if res else default

    def _set_config_value(self, key: str, value: str):
        with self._get_db_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS configuracion (
                    clave VARCHAR(50) PRIMARY KEY,
                    valor TEXT NOT NULL
                );
            """)
            conn.execute(
                "INSERT INTO configuracion (clave, valor) VALUES (%s, %s) ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor",
                (key, value)
            )
            conn.commit()

    def _get_current_balance(self, conn) -> float:
        try:
            res = conn.execute("SELECT saldo_nuevo FROM transacciones ORDER BY id DESC LIMIT 1").fetchone()
            return float(res['saldo_nuevo']) if res else 0.0
        except Exception:
            return 0.0

    # --- NUEVA FUNCIÓN PARA DAR FORMATO COLOMBIANO ---
    def _fmt_money(self, amount: float) -> str:
        """
        Convierte un float a string con formato Colombia:
        Miles separados por punto (.) y decimales por coma (,).
        Ejemplo: 512820.5 -> 512.820,50
        """
        # Primero formateamos estilo USA (1,234.56)
        us_fmt = "{:,.2f}".format(amount)
        # Luego intercambiamos caracteres
        # 1. Coma a placeholder 'X'
        # 2. Punto a Coma
        # 3. Placeholder 'X' a Punto
        return us_fmt.replace(",", "X").replace(".", ",").replace("X", ".")

    def set_commission_rate(self, new_rate_percent: float):
        decimal_rate = new_rate_percent / 100.0
        self._set_config_value('tasa_comision', str(decimal_rate))
        return f"✅ Comisión actualizada al {new_rate_percent}%."

    def reset_balance(self, new_balance: float, usuario: str):
        with self._get_db_connection() as conn:
            saldo_anterior = self._get_current_balance(conn)
            conn.execute(
                """
                INSERT INTO transacciones 
                (usuario, tipo, monto_leido, comision, saldo_anterior, saldo_nuevo, descripcion, imagen_ref)
                VALUES (%s, 'AJUSTE', 0, 0, %s, %s, 'Reset Manual de Saldo', 'COMANDO_TEXTO')
                """,
                (usuario, saldo_anterior, new_balance)
            )
            conn.commit()
        # Usamos la nueva función de formato aquí
        return f"✅ Saldo reseteado correctamente.\nNuevo Monto: ${self._fmt_money(new_balance)}"

    def analyze_image(self, image_bytes: bytes) -> float:
        """
        Analiza la imagen manejando explícitamente el formato de moneda Colombiana/Latam
        donde el punto (.) es separador de miles y la coma (,) es decimal.
        """
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        
        prompt = (
            "Analiza esta imagen de una transferencia bancaria (comprobante colombiano). "
            "Busca el MONTO TOTAL o VALOR DE LA TRANSFERENCIA. "
            "IMPORTANTE: En este formato, el punto (.) separa miles y la coma (,) separa decimales. "
            "Ignora los puntos de miles para el resultado. "
            "Responde SOLO con el número limpio (ej: si ves $ 512.820 responde 512820). "
            "Si no encuentras monto, responde 0."
        )
        
        msg = [HumanMessage(content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
        ])]
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = llm_vision.invoke(msg)
                text = response.content.strip()
                
                # Limpieza robusta
                text = text.replace("$", "").replace("COP", "").replace(" ", "").replace("*", "")
                text = text.replace(".", "") # Quitar puntos de miles
                text = text.replace(",", ".") # Cambiar coma decimal a punto Python
                
                monto_final = float(text)
                return monto_final
                
            except Exception as e:
                print(f"⚠️ Intento {attempt+1}/{max_retries} falló: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2) 
                else:
                    return 0.0 
        return 0.0

    def process_transaction(self, image_bytes: bytes, filename: str, usuario: str):
        monto = self.analyze_image(image_bytes)
        
        if monto <= 0:
            return {"status": "error", "message": "No pude leer el monto correctamente o es 0."}

        with self._get_db_connection() as conn:
            saldo_actual = self._get_current_balance(conn)
            tasa_str = self._get_config_value(conn, 'tasa_comision', '0.02')
            tasa_comision = float(tasa_str)

            tipo = ""
            comision = 0.0
            nuevo_saldo = 0.0
            
            if usuario == "PersonaA":
                tipo = "INGRESO"
                nuevo_saldo = saldo_actual + monto
                descripcion = "Recarga de fondos"
            elif usuario == "PersonaB":
                tipo = "EGRESO"
                comision = monto * tasa_comision
                nuevo_saldo = saldo_actual - monto - comision
                descripcion = f"Transferencia. Comisión ({tasa_comision*100}%): ${self._fmt_money(comision)}"
            
            conn.execute(
                """
                INSERT INTO transacciones 
                (usuario, tipo, monto_leido, comision, saldo_anterior, saldo_nuevo, descripcion, imagen_ref)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (usuario, tipo, monto, comision, saldo_actual, nuevo_saldo, descripcion, filename)
            )
            conn.commit()

            # Usamos _fmt_money para formatear los números en el mensaje final
            return {
                "status": "success",
                "mensaje_usuario": (
                    f"✅ {tipo} registrado.\n"
                    f"Monto: ${self._fmt_money(monto)}\n"
                    f"{'Comisión ('+str(tasa_comision*100)+'%): $' + self._fmt_money(comision) if comision > 0 else ''}\n"
                    f"💰 Nuevo Saldo: ${self._fmt_money(nuevo_saldo)}"
                )
            }

agent = AccountingAgent()
