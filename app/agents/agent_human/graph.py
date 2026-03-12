from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END

# --- RICH ---
from rich.console import Console
from rich.panel import Panel
console = Console(force_terminal=True)

# 1. EL STATE
class PaymentState(TypedDict):
    monto: int
    destinatario: str
    aprobado: Optional[bool] # Puede ser True, False o None (al principio)
    status: str

# 2. NODOS
def nodo_solicitud(state: PaymentState):
    # Aquí llega la petición inicial
    monto = state['monto']
    dest = state['destinatario']
    console.print(Panel(f"📝 Solicitud recibida: ${monto} para {dest}", title="Agente Pagos", border_style="blue"))
    return {"status": "esperando_aprobacion"}

def nodo_ejecutar_pago(state: PaymentState):
    # ESTE NODO ES PELIGROSO. Solo debe ejecutarse si hay aprobación.
    if state.get('aprobado') is True:
        console.print(Panel(f"💸 ¡PAGO ENVIADO! ${state['monto']}", title="Agente Pagos", border_style="green"))
        return {"status": "completado_exitosamente"}
    else:
        console.print(Panel(f"🚫 PAGO RECHAZADO por el usuario", title="Agente Pagos", border_style="red"))
        return {"status": "cancelado_por_usuario"}

# 3. GRAFO
workflow = StateGraph(PaymentState)

workflow.add_node("solicitud", nodo_solicitud)
workflow.add_node("ejecutar", nodo_ejecutar_pago)

workflow.set_entry_point("solicitud")

# Flujo lineal, PERO...
workflow.add_edge("solicitud", "ejecutar")
workflow.add_edge("ejecutar", END)

# 4. LA MAGIA: EL PUNTO DE INTERRUPCIÓN
# Compilamos el grafo diciendo: "Frena antes de entrar a 'ejecutar'"
# Esto obliga al sistema a pausar y guardar en Postgres.
payment_workflow = workflow # Exportamos el objeto para compilarlo en el router con checkpointer
