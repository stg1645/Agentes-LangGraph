from langchain_core.tools import tool

# El docstring ("""...""") es CRÍTICO. 
# La IA lee ese texto para saber CUÁNDO y CÓMO usar esta herramienta.

@tool
def multiplicar(a: int, b: int) -> int:
    """Multiplica dos números enteros. Úsalo para cálculos matemáticos precisos."""
    return a * b

@tool
def obtener_clima(ciudad: str) -> str:
    """Obtiene el clima actual de una ciudad. Útil cuando el usuario pregunta por el tiempo."""
    # Aquí simularíamos una llamada a una API real.
    return f"El clima en {ciudad} es soleado con 25°C (Simulado)"
