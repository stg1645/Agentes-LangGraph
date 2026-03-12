from typing import TypedDict, List
from langgraph.graph import StateGraph, END

# --- IMPORTAMOS RICH ---
from rich.console import Console
from rich.panel import Panel
from rich.json import JSON

# Forzamos terminal para que se vea bonito en 'docker logs'
console = Console(force_terminal=True)

# --- 1. El State (Igual que antes) ---
class CalculadoraState(TypedDict):
    numero_actual: int
    operaciones: List[str]

# --- 2. Los Nodos (Ahora con ESTILO) ---

def nodo_multiplicador(state: CalculadoraState):
    valor = state["numero_actual"]
    nuevo_valor = valor * 10
    
    # LOG VISUAL: Muestra un panel cian en la consola
    console.print(Panel(f"[bold cyan]🔄 Nodo Multiplicador[/bold cyan]\nEntrada: {valor}\nSalida: {nuevo_valor}", title="Agente Calculadora"))
    
    # Registramos en el historial
    log = state["operaciones"] + [f"Multiplicando {valor} * 10 = {nuevo_valor}"]
    
    return {"numero_actual": nuevo_valor, "operaciones": log}

def nodo_restador(state: CalculadoraState):
    valor = state["numero_actual"]
    nuevo_valor = valor - 5
    
    # LOG VISUAL: Muestra un panel magenta
    console.print(Panel(f"[bold magenta]➖ Nodo Restador[/bold magenta]\nEntrada: {valor}\nSalida: {nuevo_valor}", title="Agente Calculadora"))
    
    log = state["operaciones"] + [f"Restando {valor} - 5 = {nuevo_valor}"]
    
    return {"numero_actual": nuevo_valor, "operaciones": log}

# --- 3. El Grafo (Igual que antes) ---
workflow = StateGraph(CalculadoraState)

workflow.add_node("multiplicar", nodo_multiplicador)
workflow.add_node("restar", nodo_restador)

workflow.set_entry_point("multiplicar")
workflow.add_edge("multiplicar", "restar")
workflow.add_edge("restar", END)

# Exportamos el workflow sin compilar (como acordamos antes)
basic_workflow = workflow
