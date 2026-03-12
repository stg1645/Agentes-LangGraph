import os
from typing import TypedDict, Dict, Any, List, Optional
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, END
from pydantic import BaseModel, Field

# --- 1. ESQUEMAS DE PYDANTIC (ESTRICTOS) ---
class Transaccion(BaseModel):
    monto: float = Field(description="Monto total a pagar, sin puntos separadores de miles")
    id_cliente: int = Field(description="Exclusivamente el número identificador del cliente")
    
    # Todo lo demás es opcional y no romperá el sistema si el usuario no lo envía
    banco: Optional[str] = Field(default="No especificado", description="Nombre del banco receptor. Si el texto dice 'Venezuela' o la cuenta inicia en 0102, escribe 'Banco de Venezuela'.")
    cuenta_o_telefono: Optional[str] = Field(default="No especificado", description="Cuenta bancaria de 20 dígitos o número de teléfono si es Pago Móvil")
    beneficiario: Optional[str] = Field(default="No especificado", description="Nombre completo del beneficiario")
    cedula_rif: Optional[str] = Field(default="No especificada", description="Número de cédula o RIF (solo números y letras)")
    moneda: Optional[str] = Field(default="ARS", description="SIEMPRE 'ARS', a menos que el texto contenga 'bs', 'bolivares' o similar, en cuyo caso será 'VES'")

class ListaTransacciones(BaseModel):
    operaciones: List[Transaccion]

# --- 2. ESTADO DEL GRAFO ---
class AgentState(TypedDict):
    mensaje_original: str
    datos_extraidos: Dict[str, Any]
    es_valido: bool
    mensaje_respuesta: str

# --- 3. CONFIGURACIÓN DEL LLM (Según Reglas Maestras) ---
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"

llm = ChatOpenAI(
    model="qwen/qwen3.5-122b-a10b", # El mejor para extracción JSON y robusto ante fallos
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

llm_estructurado = llm.with_structured_output(ListaTransacciones)

# --- 4. NODOS ---
def extractor_node(state: AgentState):
    from rich.console import Console
    console = Console(force_terminal=True)
    
    # --- PRE-FILTRO DE PYTHON ---
    mensaje_minusculas = state["mensaje_original"].lower()
    
    # Verificamos si tiene la palabra "cliente" y alguna variación aceptada de "monto"
    variaciones_monto = ["monto", "momto", "moto", "mnoto","mpnto","montp","nonto","monro"]
    tiene_monto = any(variacion in mensaje_minusculas for variacion in variaciones_monto)
    tiene_cliente = "cliente" in mensaje_minusculas
    
    # Si no tiene ambas, ignoramos inmediatamente sin llamar al LLM
    if not (tiene_monto and tiene_cliente):
        console.print("[blue]ℹ️ Ignorado por Pre-Filtro: No contiene 'monto' y/o 'cliente'[/blue]")
        return {"datos_extraidos": {"operaciones": []}}

    # --- INVOCACIÓN DEL LLM ---
    console.print(f"[yellow]Analizando mensaje entrante con LLM...[/yellow]")
    
    prompt_sistema = """
    Eres un asistente experto en extracción de datos estructurados financieros a partir de conversaciones de WhatsApp. Tu tarea es analizar mensajes entrantes y extraer únicamente los reportes válidos de transferencias bancarias.

    REGLAS ESTRICTAS DE EXTRACCIÓN:
    1. Filtro de Mensajes: Ignora mensajes casuales o de sistema. Procesa solo los que contengan información de pago.
    2. Extracción del Monto:
       - Detecta la cantidad a pagar. Sé flexible con errores ortográficos como "momto", "moto", etc.
       - Si hay varios montos parciales y un "Monto total", extrae ÚNICAMENTE el "Monto total".
       - Elimina los puntos de separación de miles (ej. "15.000" debe ser 15000).
    3. Moneda (¡REGLA DE ORO!):
       - POR DEFECTO, la moneda SIEMPRE es "ARS" (Pesos Argentinos).
       - ÚNICA Y EXCLUSIVAMENTE cambiarás la moneda a "VES" si el monto va acompañado por palabras explícitas como: "bs", "bolívares", "bolivares", "ves" o similares. Si no están estas palabras, asume ARS.
    4. Identificador del Cliente:
       - Extrae EXCLUSIVAMENTE EL NÚMERO entero (Ej. de "Cliente 27" extrae 27).
    5. Otros Datos: 
       - Extrae Nombre, Cédula/RIF y Cuenta (20 dígitos) o Teléfono.
       - Banco: Infiere el banco correctamente. Si el usuario escribe "Venezuela" o si la cuenta empieza por "0102", debes escribir explícitamente "Banco de Venezuela".

    ¡CRÍTICO! FORMATO DE RESPUESTA:
    Tu respuesta debe ser ÚNICAMENTE un objeto JSON válido.
    - Usa SIEMPRE comillas dobles (") para las claves y valores. NO uses comillas simples (').
    - NO incluyas bloques de código (```json) ni texto adicional antes o después.

    EJEMPLO EXACTO DE LO QUE DEBES DEVOLVER:
    {{
      "operaciones": [
        {{
          "banco": "Banco de Venezuela",
          "cuenta_o_telefono": "01020389670100107690",
          "beneficiario": "Eduard Pérez",
          "cedula_rif": "19185827",
          "monto": 30000.0,
          "moneda": "VES",
          "id_cliente": 27
        }}
      ]
    }}
    """
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", prompt_sistema),
        ("user", "Extrae la información de este mensaje:\n\n{mensaje}")
    ])
    
    cadena = prompt | llm_estructurado
    
    try:
        resultado = cadena.invoke({"mensaje": state["mensaje_original"]})
        
        # Compatibilidad a prueba de balas para Pydantic V1, V2 y diccionarios directos
        if isinstance(resultado, dict):
            datos = resultado
        elif hasattr(resultado, "model_dump"):
            datos = resultado.model_dump()
        else:
            datos = resultado.dict()
            
        console.print("[green]✅ Extracción LLM exitosa[/green]")
        return {"datos_extraidos": datos}
        
    except Exception as e:
        # ¡Aquí desenmascaramos al culpable!
        console.print(f"[red]❌ ERROR CRÍTICO EN LLM: {str(e)}[/red]")
        return {"datos_extraidos": {"operaciones": []}}

def validator_node(state: AgentState):
    datos = state.get("datos_extraidos", {}).get("operaciones", [])
    
    if not datos:
        return {
            "es_valido": False, 
            "mensaje_respuesta": "Ignorado: No se detectaron operaciones válidas."
        }
        
    errores = []
    operaciones_limpias = []

    for idx, op in enumerate(datos):
        cuenta = op["cuenta_o_telefono"].replace(" ", "").replace("-", "").strip()
        # Validar si es transferencia (20 dígitos)
        if len(cuenta) < 10:
            errores.append(f"Operación {idx+1}: La cuenta o teléfono '{cuenta}' es inválida.")
        
        op["cuenta_o_telefono"] = cuenta
        operaciones_limpias.append(op)

    if errores:
        return {
            "es_valido": False, 
            "mensaje_respuesta": "❌ Error de validación:\n" + "\n".join(errores)
        }
    
    # Formateo de respuesta exitosa
    res_text = "✅ *Despacho(s) Registrado(s):*\n"
    for op in operaciones_limpias:
        res_text += f"• {op['monto']:,.0f} {op['moneda']} a {op['banco']} (*{op['cuenta_o_telefono'][-4:]}) - Cli {op['id_cliente']}\n"

    return {
        "es_valido": True, 
        "datos_extraidos": {"operaciones": operaciones_limpias},
        "mensaje_respuesta": res_text
    }

def route_validation(state: AgentState):
    if state["es_valido"]:
        return "save_to_db_node"
    return END

def save_to_db_node(state: AgentState):
    operaciones = state["datos_extraidos"]["operaciones"]
    
    # Aquí irá tu lógica de SQLAlchemy para insertar en PostgreSQL
    # from app.core import database
    # for op in operaciones:
    #     insert_query(op)
    
    from rich.console import Console
    Console().print(f"[green]Guardado en DB: {len(operaciones)} operaciones[/green]")
    
    return state

# --- 5. ENSAMBLAJE DEL GRAFO ---
workflow = StateGraph(AgentState)

workflow.add_node("extractor", extractor_node)
workflow.add_node("validator", validator_node)
workflow.add_node("save_to_db_node", save_to_db_node)

workflow.set_entry_point("extractor")
workflow.add_edge("extractor", "validator")
workflow.add_conditional_edges("validator", route_validation)
workflow.add_edge("save_to_db_node", END)

# No usamos checkpointer aquí porque es un procesamiento transaccional (stateless)
agent_workflow = workflow.compile()
