"""
Audit Swarm Agent - Multi-model image analysis with consensus pattern.
"""
import os
import json
import base64
import asyncio
from typing import TypedDict, Dict, Annotated
from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

# Imports específicos de modelos
from langchain_openai import ChatOpenAI  # Para GLM vía OpenRouter
from google import genai                 # Para Gemini Juez (Nativo)
from google.genai import types
import dashscope                         # Para Qwen (Nativo)
import psycopg
from psycopg.rows import dict_row

# --- CONFIGURACIÓN DE BASE DE DATOS ---
DB_URI = os.environ.get("DATABASE_URL", "postgresql://chatwoot:1645@chatwoot-postgres:5432/chatwoot")

def get_db_connection():
    return psycopg.connect(DB_URI, row_factory=dict_row)

# --- PROMPT BASE ---
SYSTEM_PROMPT_OCR = (
    "Eres un asistente contable experto en Colombia. Tu tarea es extraer el MONTO TOTAL o VALOR DE LA TRANSFERENCIA.\n"
    "REGLAS CRÍTICAS DE FORMATO (COP):\n"
    "1. El PUNTO (.) separa MILES (Ej: 1.000 es mil).\n"
    "2. La COMA (,) separa DECIMALES (Ej: 50,50 es cincuenta con cincuenta).\n"
    "3. Ignora el símbolo ' y letras 'COP'.\n"
    "4. Si ves '100.000', retorna 100000.0\n"
    "5. Explica brevemente tu razonamiento visual (dónde viste el número).\n"
    "Responde ESTRICTAMENTE este JSON: {\"amount\": 12345.67, \"reasoning\": \"Texto breve...\"}"
)

# --- CLASES DE ESTADO ---
class AnalysisResult(TypedDict):
    amount: float
    reasoning: str

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    image_base64: str
    filename: str
    usuario: str  # PersonaA o PersonaB
    results: Dict[str, AnalysisResult]
    final_amount: float
    decision_log: str
    formatted_response: str

# ---------------------------------------------------------
# 1. PERITOS (WORKERS)
# ---------------------------------------------------------

async def call_qwen_worker(image_base64: str) -> AnalysisResult:
    """Perito 1: Alibaba Qwen-VL-Max (Nativo)"""
    try:
        dashscope.api_key = os.getenv("DASHSCOPE_API_KEY")
        # dashscope.base_http_api_url = "https://dashscope-intl.aliyuncs.com/api/v1" # Descomentar si usas la API internacional explícita

        messages = [
            {
                "role": "user",
                "content": [
                    {"image": f"data:image/jpeg;base64,{image_base64}"},
                    {"text": SYSTEM_PROMPT_OCR}
                ]
            }
        ]
        response = dashscope.MultiModalConversation.call(
            model='qwen-vl-max',
            messages=messages
        )

        if response.status_code == 200:
            text = response.output.choices[0].message.content[0]['text']
            # Limpieza básica de JSON markdown
            text = text.replace("```json", "").replace("```", "").strip()
            data = json.loads(text)
            return {
                "amount": float(data.get("amount", 0.0)),
                "reasoning": data.get("reasoning", "Qwen OCR")
            }
        print(f"⚠️ Qwen Error Status: {response.status_code} - {response.message}")
        return {"amount": -1.0, "reasoning": f"Error API Qwen: {response.message}"}
    except Exception as e:
        print(f"🔴 Excepción Qwen: {str(e)}")
        return {"amount": -1.0, "reasoning": f"Excepción: {str(e)}"}


async def call_glm_worker(image_base64: str) -> AnalysisResult:
    """Perito 2: Zhipu AI GLM-4.6V (Vía OpenRouter con LangChain)"""
    try:
        # Configuración basada en tu ejemplo funcional
        llm = ChatOpenAI(
            model="z-ai/glm-4.6v",
            openai_api_key=os.getenv("OPENROUTER_API_KEY"),
            openai_api_base="https://openrouter.ai/api/v1",
            temperature=0.1,
            max_tokens=1024
        )

        # Estructura correcta para LangChain + Vision
        msg = HumanMessage(content=[
            {"type": "text", "text": SYSTEM_PROMPT_OCR},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}}
        ])

        response = await llm.ainvoke([msg])
        
        # Limpieza robusta de la respuesta (GLM a veces es hablador)
        text = response.content.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.replace("```", "").strip()

        data = json.loads(text)
        return {
            "amount": float(data.get("amount", 0.0)),
            "reasoning": data.get("reasoning", "GLM OCR")
        }
    except Exception as e:
        print(f"🔴 Excepción GLM: {str(e)}")
        return {"amount": -1.0, "reasoning": f"Excepción: {str(e)}"}

# ---------------------------------------------------------
# 2. EL JUEZ (GEMINI 2.5 FLASH)
# ---------------------------------------------------------

async def call_gemini_judge(image_base64: str, res_qwen: AnalysisResult, res_glm: AnalysisResult) -> float:
    """Juez: Google Gemini 2.5 Flash (Cliente Nativo)"""
    try:
        client = genai.Client(
            api_key=os.getenv("GOOGLE_API_KEY"),
            http_options={'api_version': 'v1beta'}
        )

        prompt_juez = (
            f"Actúa como JUEZ SUPREMO DE AUDITORÍA. Hay discrepancia entre dos IAs.\n"
            f"- Qwen dice: {res_qwen['amount']} (Argumento: {res_qwen['reasoning']})\n"
            f"- GLM dice: {res_glm['amount']} (Argumento: {res_glm['reasoning']})\n\n"
            f"Tu tarea: Mira la imagen adjunta. Decide quién tiene la razón basándote en el formato colombiano (Miles = punto, Decimales = coma).\n"
            f"Responde SOLO JSON: {{\"final_amount\": <float>, \"verdict\": \"Ganó X porque...\"}}"
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_text(prompt_juez),
                types.Part.from_bytes(base64.b64decode(image_base64), "image/jpeg")
            ],
            config=types.GenerateContentConfig(response_mime_type="application/json")
        )

        data = json.loads(response.text)
        return float(data.get("final_amount", 0.0))
    except Exception as e:
        print(f"🔴 Error Juez Gemini: {e}")
        # Fallback: Si el juez falla, tomamos el mayor valor por seguridad (o el promedio)
        return max(res_qwen['amount'], res_glm['amount'])

# ---------------------------------------------------------
# 4. NODOS DEL GRAFO
# ---------------------------------------------------------

async def node_analyze(state: AgentState) -> AgentState:
    """Ejecuta Qwen y GLM en paralelo"""
    img = state["image_base64"]
    # Ejecutamos ambos en paralelo
    res_qwen, res_glm = await asyncio.gather(
        call_qwen_worker(img),
        call_glm_worker(img)
    )
    return {
        "results": {"qwen": res_qwen, "glm": res_glm},
        "messages": [
            HumanMessage(content=f"🔍 Análisis Qwen: {res_qwen['amount']}"),
            HumanMessage(content=f"🔍 Análisis GLM: {res_glm['amount']}")
        ]
    }

async def node_decide(state: AgentState) -> AgentState:
    """Verifica si hay consenso"""
    q = state["results"]["qwen"]
    g = state["results"]["glm"]
    val_q = q["amount"]
    val_g = g["amount"]

    # 1. Fallos técnicos (Si uno da -1, confiamos en el otro)
    if val_q <= 0 and val_g > 0:
        return {"final_amount": val_g, "decision_log": f"⚠️ Qwen falló. Gana GLM: {val_g}"}
    if val_g <= 0 and val_q > 0:
        return {"final_amount": val_q, "decision_log": f"⚠️ GLM falló. Gana Qwen: {val_q}"}

    # 2. Consenso (Diferencia menor a 1 peso)
    if abs(val_q - val_g) < 1.0:
        log = f"✅ Consenso Automático: {val_q}"
        return {"final_amount": val_q, "decision_log": log}

    # 3. Discrepancia -> Juez
    final = await call_gemini_judge(state["image_base64"], q, g)
    log = f"⚖️ Decisión del Juez: {final} (Qwen:{val_q} vs GLM:{val_g})"
    return {"final_amount": final, "decision_log": log}

def _fmt_money(amount: float) -> str:
    """Formatear dinero estilo colombiano: 1.234,56"""
    us_fmt = "{:,.2f}".format(amount)
    return us_fmt.replace(",", "X").replace(".", ",").replace("X", ".")

def _get_current_balance(conn) -> float:
    """Obtener saldo actual de la base de datos"""
    try:
        res = conn.execute("SELECT saldo_nuevo FROM transacciones ORDER BY id DESC LIMIT 1").fetchone()
        return float(res['saldo_nuevo']) if res else 0.0
    except Exception:
        return 0.0

def _get_config_value(conn, key: str, default: str) -> str:
    """Obtener valor de configuración de DB"""
    res = conn.execute("SELECT valor FROM configuracion WHERE clave = %s", (key,)).fetchone()
    return res['valor'] if res else default

def _process_transaction(amount: float, usuario: str, decision_log: str) -> str:
    """
    Procesar transacción y generar mensaje al usuario.
    Igual que el agente accounting.
    """
    with psycopg.connect(DB_URI, row_factory=dict_row) as conn:
        saldo_actual = _get_current_balance(conn)
        tasa_str = _get_config_value(conn, 'tasa_comision', '0.02')
        tasa_comision = float(tasa_str)

        tipo = ""
        comision = 0.0
        nuevo_saldo = 0.0
        descripcion = ""

        if usuario == "PersonaA":
            tipo = "INGRESO"
            nuevo_saldo = saldo_actual + amount
            descripcion = "Recarga de fondos"
        elif usuario == "PersonaB":
            tipo = "EGRESO"
            comision = amount * tasa_comision
            nuevo_saldo = saldo_actual - amount - comision
            descripcion = f"Transferencia. Comisión ({tasa_comision*100}%): ${_fmt_money(comision)}"

        conn.execute(
            """
            INSERT INTO transacciones
            (usuario, tipo, monto_leido, comision, saldo_anterior, saldo_nuevo, descripcion, imagen_ref)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (usuario, tipo, amount, comision, saldo_actual, nuevo_saldo, decision_log, "AUDIT_SWARM")
        )
        conn.commit()

        # Formatear mensaje igual que accounting
        comision_fmt = _fmt_money(comision) if comision > 0 else ""
        msg = (
            f"✅ {tipo} registrado.\n"
            f"Monto: ${_fmt_money(amount)}\n"
            f"{'Comisión (' + str(tasa_comision*100) + '%): $' + comision_fmt if comision > 0 else ''}\n"
            f"💰 Nuevo Saldo: ${_fmt_money(nuevo_saldo)}"
        )
        return msg


def node_format(state: AgentState) -> AgentState:
    """Formateo final - sigue estructura del agente accounting"""
    amount = state["final_amount"]
    usuario = state.get("usuario", "PersonaA")  # Default a PersonaA (ingreso)
    decision_log = state['decision_log']

    # Procesar transacción y generar mensaje
    formatted_response = _process_transaction(amount, usuario, decision_log)

    return {
        "formatted_response": formatted_response,
        "messages": [HumanMessage(content=formatted_response)]
    }

# --- DEFINICIÓN DEL WORKFLOW ---
workflow = StateGraph(AgentState)
workflow.add_node("analyze", node_analyze)
workflow.add_node("decide", node_decide)
workflow.add_node("format", node_format)

workflow.set_entry_point("analyze")
workflow.add_edge("analyze", "decide")
workflow.add_edge("decide", "format")
workflow.add_edge("format", END)

agent_workflow = workflow
