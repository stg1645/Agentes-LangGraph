from typing import TypedDict, Literal
from langgraph.graph import StateGraph, END

# --- RICH (Para logs bonitos en Docker) ---
from rich.console import Console
from rich.panel import Panel
console = Console(force_terminal=True)

# 1. EL STATE
class ManagerState(TypedDict):
    numero: int
    camino_tomado: str # Para saber por dónde se fue

# 2. LOS NODOS DE TRABAJO
def nodo_miniaturizar(state: ManagerState):
    val = state['numero']
    nuevo_val = int(val / 2)
    console.print(Panel(f"[bold red]⬇️ MINIATURIZAR[/bold red]\n{val} -> {nuevo_val}", border_style="red"))
    return {"numero": nuevo_val, "camino_tomado": "division"}

def nodo_amplificar(state: ManagerState):
    val = state['numero']
    nuevo_val = val * 100
    console.print(Panel(f"[bold green]⬆️ AMPLIFICAR[/bold green]\n{val} -> {nuevo_val}", border_style="green"))
    return {"numero": nuevo_val, "camino_tomado": "multiplicacion"}

# 3. LA LÓGICA DE DECISIÓN (El Router Interno)
# Esta función no modifica el estado, solo "mira" y "decide"
def decidir_camino(state: ManagerState) -> Literal["camino_grande", "camino_pequeno"]:
    valor = state['numero']
    
    if valor > 100:
        console.print(f"[yellow]⚡ Decisión: {valor} es GRANDE (>100). Vamos a reducirlo.[/yellow]")
        return "camino_grande" # Esto coincide con el nombre en el grafo abajo
    else:
        console.print(f"[yellow]⚡ Decisión: {valor} es PEQUEÑO (<=100). Vamos a agrandarlo.[/yellow]")
        return "camino_pequeno"

# 4. ARMADO DEL GRAFO
workflow = StateGraph(ManagerState)

# Añadimos los nodos
workflow.add_node("miniaturizador", nodo_miniaturizar)
workflow.add_node("amplificador", nodo_amplificar)

# DEFINIMOS EL PUNTO DE ENTRADA CON CONDICIONAL
# En lugar de ir a un nodo, vamos a una CONDICIÓN.
# Sintaxis: add_conditional_edges(origen, función_decisora, diccionario_de_caminos)
workflow.set_conditional_entry_point(
    decidir_camino,
    {
        "camino_grande": "miniaturizador",
        "camino_pequeno": "amplificador"
    }
)

# Ambos nodos terminan el flujo
workflow.add_edge("miniaturizador", END)
workflow.add_edge("amplificador", END)

# Exportamos sin compilar
conditional_workflow = workflow
