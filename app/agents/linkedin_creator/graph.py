"""
Agente LinkedIn Creator - LangGraph Workflow.
Arquitectura: Human-in-the-Loop con Router Semántico (LLM-based).
Stack: Alibaba Cloud Qwen (Max/VL) + Google Imagen 3 (SDK moderno: google-genai) + AWS S3 + Jina Reader.
"""

import os
import re
from typing import TypedDict, Annotated, Literal, Optional
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
# NOTA: Ya no importamos MemorySaver aquí porque usaremos PostgreSQL en el router
from rich.console import Console
from rich.panel import Panel

# Importar herramientas locales
from app.agents.linkedin_creator.tools_analysis import scrape_url, get_youtube_transcript, extract_video_id
from app.agents.linkedin_creator.tools_image import (
    generate_image_with_google,
    IMAGE_TEMPLATES,
    classify_post_type,
    build_image_prompt_from_template
)

console = Console(force_terminal=True)

# --- CONFIGURACIÓN ALIBABA CLOUD (QWEN) ---
LLM_API_KEY = os.environ.get("DASHSCOPE_API_KEY")
LLM_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"

# Modelos Qwen
LLM_MODEL = "qwen-max"
VISION_MODEL = "qwen-vl-max"

# Cliente Principal
llm = ChatOpenAI(
    model=LLM_MODEL,
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0.7,
    request_timeout=30,
    max_retries=2
)

# Cliente de Visión
llm_vision = ChatOpenAI(
    model=VISION_MODEL,
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0,
    max_tokens=1000,
    request_timeout=30,
    max_retries=2
)

# --- ESTADO DEL AGENTE ---
class CreatorState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    thread_id: str
    input_urls: list[str]
    scraped_content: str
    image_data: Optional[str]
    image_analysis: str
    image_intent: Literal["pending", "use_user_photo", "generate_ai_photo"]
    draft_text: Optional[str]
    generated_image_url: Optional[str]
    generated_image_path: Optional[str]
    status: Literal["analyzing", "interviewing", "drafting", "review_text",
                    "preparing_image", "review_image", "ready"]
    interview_count: int
    review_text_count: int
    review_image_count: int

# ========================================
# HELPER: CLASIFICADOR SEMÁNTICO
# ========================================

def classify_intent(user_input: str, context_stage: str) -> str:
    """
    Usa el LLM para determinar la intención del usuario sin depender de palabras clave exactas.
    Retorna: APPROVE, REVISE, GENERATE, o CHAT.
    """
    prompt = f"""
    Actúa como un clasificador de intenciones para un asistente de creación de contenido.
    
    CONTEXTO ACTUAL: {context_stage}
    INPUT DEL USUARIO: "{user_input}"
    
    Instrucciones:
    Clasifica lo que el usuario quiere hacer en una de estas categorías:
    
    1. APPROVE: El usuario está satisfecho, dice "sí", "ok", "me gusta", "adelante", "perfecto", o quiere pasar a la siguiente etapa (ej: quiere la imagen).
    2. REVISE: El usuario quiere cambios, correcciones, otro tono, o no le gusta el resultado.
    3. GENERATE: (Solo si estamos en entrevista) El usuario quiere dejar de hablar y generar el borrador.
    4. CHAT: El usuario está respondiendo una pregunta de la entrevista o dando información normal.
    
    Responde SOLAMENTE con una palabra: APPROVE, REVISE, GENERATE, o CHAT.
    """
    try:
        response = llm.invoke([SystemMessage(content=prompt)])
        intent = response.content.strip().upper().replace(".", "")
        console.print(f"[dim]🧠 Semantic Router: '{user_input}' -> {intent}[/dim]")
        return intent
    except:
        return "CHAT" # Fallback conservador

# ========================================
# ROUTERS
# ========================================

def router_interview(state: CreatorState) -> Literal["interview_user", "draft_post", "prepare_image", "ready", "__end__"]:
    """
    Router Semántico: Combina verificación de datos (Sherlock) con clasificación LLM.
    """
    messages = state.get("messages", [])
    if not messages: return "__end__"

    # 1. Determinar Fase Real basada en DATOS (Data over Chat)
    has_draft = state.get("draft_text") is not None and len(state.get("draft_text")) > 10
    has_image = state.get("generated_image_url") is not None
    
    current_phase = "interview"
    if has_draft and not has_image: current_phase = "review_text"
    if has_image: current_phase = "review_image"

    # 2. Recuperar último mensaje HUMANO
    last_human_msg = next((m for m in reversed(messages) if isinstance(m, HumanMessage)), None)
    user_input = last_human_msg.content if last_human_msg else ""
    
    # 3. Clasificación Semántica (¡Adiós palabras clave!)
    intent = classify_intent(user_input, current_phase)
    
    # --- LOGICA DE NAVEGACIÓN ---

    # Escenario: Estamos revisando texto
    if current_phase == "review_text":
        if intent == "APPROVE": # "Me gusta", "Pasa a la imagen", "Dale"
            console.print("[green]⏩ Salto Semántico: Texto Aprobado -> Iniciando Imagen Limpia[/green]")
            return "prepare_image"
        if intent == "REVISE": # "Cambia esto", "No me gusta"
            return "draft_post"
        # Si es CHAT, asumimos que está dando feedback para una revisión
        if intent == "CHAT":
            return "draft_post"

    # Escenario: Estamos revisando imagen
    if current_phase == "review_image":
        if intent == "APPROVE": # "Quedó genial", "Listo", "Guardar"
            console.print("[green]⏩ Salto Semántico: Imagen Aprobada -> Fin[/green]")
            return "ready"
        if intent == "REVISE":
            return "review_image" # O prepare_image para regenerar

    # Escenario: Entrevista
    if current_phase == "interview":
        if intent == "GENERATE": # "Hazlo ya", "Suficiente info"
            console.print("[green]▶️ Intención de Generar detectada[/green]")
            return "draft_post"
        
    # Pausa técnica si el último mensaje fue del AI
    last_msg = messages[-1]
    if isinstance(last_msg, AIMessage):
        return "__end__"

    return "interview_user"

# Los otros routers pueden ser simplificados o eliminados si router_interview maneja todo,
# pero para mantener la estructura, usaremos el mismo clasificador o lógica simple.
# NOTA: En tu grafo original, router_interview es el "Dispatcher Maestro", así que
# router_review_text y router_review_image se vuelven redundantes si el flujo siempre
# pasa por interview_user primero. Sin embargo, los mantendré simples por seguridad.

def router_review_text(state: CreatorState) -> Literal["review_text", "prepare_image", "__end__"]:
    messages = state.get("messages", [])
    if not messages: return "__end__"
    last_msg = messages[-1]
    
    if isinstance(last_msg, AIMessage): return "__end__" # Esperar input
    
    # Usar lógica semántica también aquí
    intent = classify_intent(last_msg.content, "review_text")
    
    if intent == "APPROVE": return "prepare_image"
    if intent == "REVISE": return "draft_post"
    if intent == "CHAT": return "draft_post" # Asumir que feedback es para cambiar
    
    return "__end__"

def router_review_image(state: CreatorState) -> Literal["review_image", "ready", "__end__"]:
    messages = state.get("messages", [])
    if not messages: return "__end__"
    last_msg = messages[-1]
    
    if isinstance(last_msg, AIMessage): return "__end__"
    
    intent = classify_intent(last_msg.content, "review_image")
    
    if intent == "APPROVE": return "ready"
    return "review_image"

# ========================================
# NODOS (Sin cambios mayores, solo la protección de estado en interview)
# ========================================

def analyze_urls_node(state: CreatorState) -> CreatorState:
    console.print(Panel("🔍 Analizando URLs...", title="[yellow]LinkedIn Creator[/yellow]", border_style="yellow"))
    urls = state.get("input_urls", [])

    # Debug para ver qué está pasando realmente
    content_len = len(state.get("scraped_content", "") or "")
    curr_status = state.get("status")
    console.print(f"[dim]DEBUG URLs: {len(urls)} | Content: {content_len} chars | Status: {curr_status}[/dim]")

    # CASO A: No hay URLs nuevas (Conversación de seguimiento)
    if not urls:
        # ¡NO BORRAR NADA!
        # Solo aseguramos que haya un status válido si es el primer mensaje
        if not curr_status:
             return {**state, "status": "interviewing"}
        return state

    # CASO B: Hay URLs nuevas (Nuevo análisis)
    youtube_urls = [url for url in urls if extract_video_id(url)]
    web_urls = [url for url in urls if not extract_video_id(url)]

    msg = f"Análisis: {len(youtube_urls)} Videos, {len(web_urls)} Webs."
    return {**state, "messages": state["messages"] + [AIMessage(content=msg)], "status": "analyzing"}

def scrape_content_node(state: CreatorState) -> CreatorState:
    # Usando tu lógica de herramientas (asegúrate de que tools_analysis esté actualizado con el fix de Jina)
    urls = state.get("input_urls", [])
    if not urls: return {**state, "scraped_content": "", "status": "interviewing"}
    
    console.print(Panel(f"📄 Scraping {len(urls)} URLs...", title="[magenta]Scraping[/magenta]", border_style="magenta"))
    # ... (Tu lógica de scraping existente va aquí) ...
    # Para brevedad del script, asumo que las funciones importadas funcionan.
    
    # SIMULACIÓN DE SCRAPING (Para que el código corra si no tienes las tools a mano)
    # En producción, usa tu código original que llama a scrape_url/get_youtube_transcript
    all_content = []
    for url in urls:
        video_id = extract_video_id(url)
        if video_id:
            res = get_youtube_transcript(url) # Tu función blindada
            if res.get("success"): all_content.append(res["content"])
        else:
            res = scrape_url(url) # Tu función blindada
            if res.get("success"): all_content.append(res["content"])
            
    scraped_text = "\n".join(all_content)
    return {**state, "scraped_content": scraped_text, "status": "interviewing"}

def analyze_image_node(state: CreatorState) -> CreatorState:
    # Mantener tu lógica original
    return {**state, "status": "interviewing"} 

def interview_user_node(state: CreatorState) -> CreatorState:
    """Entrevista con PROTECCIÓN ANTI-ALUCINACIÓN."""
    console.print(Panel("🎙️ Entrevistando...", title="[yellow]Entrevista[/yellow]", border_style="yellow"))

    # Debug Contexto
    content_len = len(state.get("scraped_content", "") or "")
    console.print(f"[bold magenta]🔍 DEBUG CONTEXTO:[/bold magenta] {content_len} caracteres.")

    count = state.get("interview_count", 0) + 1

    # Construcción del Bloque de Contexto
    scraped_text = state.get("scraped_content", "")
    context_block = ""
    if scraped_text:
        context_block = f"""
        vvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvv
        🚨 IMPORTANTE: CONTENIDO EXTRAÍDO DEL LINK 🚨
        (YO, el sistema, ya vi el video por ti. AQUÍ ESTÁ LA TRANSCRIPCIÓN. ÚSALA.)

        {scraped_text[:6000]}... [truncado para brevedad]
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        """
    else:
        context_block = "⚠️ AÚN NO HAY CONTENIDO EXTRAÍDO."

    # Prompt Blindado
    interview_prompt = f"""
    Eres un experto en LinkedIn.

    ESTADO DEL SISTEMA:
    - Thread ID: {state['thread_id']}
    - Fase actual: {state.get('status')}

    {context_block}

    INSTRUCCIONES CRÍTICAS:
    1. ¡NO intentes acceder a ninguna URL que te de el usuario!
    2. Si ves texto arriba en "CONTENIDO EXTRAÍDO", asume que ESE es el contenido del video/artículo.
    3. Si el usuario te manda un link, NO digas "no puedo ver el link". Di: "He analizado el contenido del enlace..." y demuestra que leíste la transcripción de arriba.

    OBJETIVO:
    - Si acabas de recibir el contenido: Haz un breve resumen de 1 frase y pregunta el ángulo para el post.
    - Si el usuario dice "Avanzar/Generar": Responde solo "Entendido." (El sistema manejará el resto).
    """

    try:
        # Invocación
        response = llm.invoke([SystemMessage(content=interview_prompt)] + state["messages"])

        # Protección de Estado (Mantenemos tu lógica de protección)
        current_status = state.get("status", "interviewing")
        next_status = "interviewing"
        if current_status in ["review_text", "review_image", "ready"]:
            next_status = current_status

        return {**state, "messages": state["messages"] + [response], "interview_count": count, "status": next_status}
    except Exception as e:
        return state

def draft_post_node(state: CreatorState) -> CreatorState:
    console.print(Panel("✍️ Redactando...", title="[green]Drafting[/green]", border_style="green"))
    draft_prompt = f"Crea un post viral de LinkedIn con este contexto:\n{state.get('scraped_content')[:3000]}"
    response = llm.invoke([SystemMessage(content=draft_prompt)] + state["messages"])
    draft = response.content.replace("markdown", "").replace("```", "").strip()
    return {**state, "draft_text": draft, "status": "review_text"}

def review_text_node(state: CreatorState) -> CreatorState:
    console.print(Panel("👀 Revisión de Texto...", title="[yellow]Review[/yellow]", border_style="yellow"))
    count = state.get("review_text_count", 0) + 1
    msg = f"📝 BORRADOR:\n\n{state.get('draft_text')}\n\n¿Qué te parece?"
    return {**state, "messages": state["messages"] + [AIMessage(content=msg)], "review_text_count": count, "status": "review_text"}

def prepare_image_node(state: CreatorState) -> CreatorState:
    """
    Prepara la fase de generación de imagen, limpiando cualquier dato previo.
    Esto evita confusiones con URLs de imágenes viejas de la base de datos.
    """
    console.print(Panel("🧹 Limpiando datos previos de imagen...", title="[yellow]Preparación[/yellow]", border_style="yellow"))

    return {
        **state,
        "messages": state["messages"] + [AIMessage(content="🎨 Generando imagen IA...")],
        "image_intent": "generate_ai_photo",
        "status": "review_image",
        # LIMPIEZA CRÍTICA: Eliminar datos de imagen previa
        "generated_image_url": None,
        "generated_image_path": None
    }

# --- NODO DE IMAGEN CON GOOGLE IMAGEN 3 ---
def review_image_node(state: CreatorState) -> CreatorState:
    console.print(Panel("🖼️ Diseñando Estrategia Visual (Google Imagen 3)...", title="[magenta]Visual Director[/magenta]", border_style="magenta"))
    count = state.get("review_image_count", 0) + 1
    draft_text = state.get("draft_text", "")

    try:
        console.print("[dim]🎨 Clasificando tipo de post y seleccionando template...[/dim]")

        # USAR TEMPLATES PREDEFINIDOS EN LUGAR DE GENERAR CON LLM
        template_key, template = classify_post_type(draft_text)

        console.print(f"[dim]✅ Template seleccionado: {template['name']} - {template['description']}[/dim]")

        # Construir prompt optimizado con template
        visual_prompt = build_image_prompt_from_template(template, draft_text)

        console.print(f"[dim]✨ Visual Prompt generado con template:[/dim]")
        console.print(f"[dim]{visual_prompt[:200]}...[/dim]")

        # Llamar a la herramienta de Google Imagen 3
        tool_result = generate_image_with_google.invoke(visual_prompt)
        tool_result_str = str(tool_result)

        console.print(f"[dim]🔍 Resultado herramienta: {tool_result_str[:200]}[/dim]")

        # VALIDACIÓN CON MARCADOR DE ÉXITO
        if "RESULTADO_EXITOSO" in tool_result_str:
            # Extraer la URL de forma segura después del marcador
            gen_url = tool_result_str.split("RESULTADO_EXITOSO: ")[1].strip()

            console.print(f"[green]✅ Imagen persistida en S3: {gen_url}[/green]")

            msg = f"🖼️ IMAGEN ESTRATÉGICA GENERADA (Google Imagen 3):\n\n**Type:** {template['name']}\n**URL:** {gen_url}\n\nDiseñé este concepto basándome en la estructura de tu post. ¿Te sirve?"

            return {
                **state,
                "messages": state["messages"] + [AIMessage(content=msg)],
                "generated_image_url": gen_url,
                "review_image_count": count,
                "status": "review_image"
            }
        else:
            # La herramienta falló en el proceso
            console.print(f"[red]❌ La herramienta falló: {tool_result_str}[/red]")
            raise Exception(f"La herramienta falló en el proceso: {tool_result_str}")

    except Exception as e:
        console.print(f"[red]❌ Error imagen: {e}[/red]")
        return {**state, "messages": state["messages"] + [AIMessage(content=f"⚠️ Error visual: {str(e)}")], "status": "review_image"}

def ready_node(state: CreatorState) -> CreatorState:
    console.print(Panel("✅ POST COMPLETO", title="[green]Ready[/green]", border_style="green"))
    final_msg = f"🎉 POST LISTO.\nURL Imagen: {state.get('generated_image_url')}"
    return {**state, "messages": state["messages"] + [AIMessage(content=final_msg)], "status": "ready"}

# ========================================
# GRAFO
# ========================================

def create_linkedin_creator_graph():
    workflow = StateGraph(CreatorState)

    # Nodos
    workflow.add_node("analyze_urls", analyze_urls_node)
    workflow.add_node("scrape_content", scrape_content_node)
    workflow.add_node("analyze_image", analyze_image_node)
    workflow.add_node("interview_user", interview_user_node)
    workflow.add_node("draft_post", draft_post_node)
    workflow.add_node("review_text", review_text_node)
    workflow.add_node("prepare_image", prepare_image_node)
    workflow.add_node("review_image", review_image_node)
    workflow.add_node("ready", ready_node)

    # Entry Point
    workflow.set_entry_point("analyze_urls")

    # --- FIX: Desvío Condicional para evitar borrado de memoria ---
    def route_after_analysis(state):
        if state.get("input_urls"):
            return "scrape_content"
        return "interview_user"

    workflow.add_conditional_edges(
        "analyze_urls",
        route_after_analysis,
        {"scrape_content": "scrape_content", "interview_user": "interview_user"}
    )
    # -------------------------------------------------------------

    # Router Scrape (Mantener igual)
    workflow.add_conditional_edges(
        "scrape_content",
        lambda s: "analyze_image" if s.get("image_data") else "interview_user",
        {"analyze_image": "analyze_image", "interview_user": "interview_user"}
    )
    workflow.add_edge("analyze_image", "interview_user")

    # Router Semántico Principal (Mantener igual)
    workflow.add_conditional_edges("interview_user", router_interview,
        {"interview_user": "interview_user", "draft_post": "draft_post",
         "prepare_image": "prepare_image", "ready": "ready", "__end__": END}
    )

    # Router Texto (Mantener igual)
    workflow.add_conditional_edges("review_text", router_review_text,
        {"draft_post": "draft_post", "prepare_image": "prepare_image", "__end__": END}
    )

    # Edges Intermedios
    workflow.add_edge("draft_post", "review_text")
    workflow.add_edge("prepare_image", "review_image")

    # Router Imagen (Mantener igual)
    workflow.add_conditional_edges("review_image", router_review_image,
        {"review_image": "review_image", "ready": "ready", "__end__": END}
    )

    workflow.add_edge("ready", END)

    return workflow

# ========================================
# DEFINICIÓN FINAL DEL APP
# ========================================

# 1. Crear el Grafo
workflow = create_linkedin_creator_graph()

# 2. EXPORTAR SIN COMPILAR (IMPORTANTE)
# No usamos MemorySaver aquí. El Router (router.py) se encargará de
# compilarlo usando database.checkpointer (PostgreSQL).
linkedin_creator_workflow = workflow
