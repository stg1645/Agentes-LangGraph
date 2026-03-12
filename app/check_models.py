import os
from google import genai
from rich.console import Console
from rich.table import Table

console = Console()

def list_available_models():
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        console.print("[red]❌ Error: GOOGLE_API_KEY no configurada[/red]")
        return

    try:
        # Cliente moderno (v1beta)
        client = genai.Client(api_key=api_key, http_options={'api_version': 'v1beta'})

        console.print("[bold blue]🔍 Consultando API de Google AI Studio...[/bold blue]")

        # Obtener lista iterador
        models_pager = client.models.list()

        table = Table(title="Modelos Disponibles")
        table.add_column("ID del Modelo (name)", style="cyan")
        table.add_column("Nombre Visible (display_name)", style="green")

        found_imagen = False
        count = 0

        for model in models_pager:
            count += 1
            # Acceso seguro a atributos usando getattr
            model_id = getattr(model, 'name', 'Unknown')
            display_name = getattr(model, 'display_name', 'N/A')

            # Detectar si es un modelo de imagen por el nombre
            if "imagen" in model_id.lower() or "image" in str(display_name).lower():
                found_imagen = True
                model_id = f"[bold yellow]{model_id}[/bold yellow] 🌟"

            table.add_row(model_id, display_name)

        if count == 0:
            console.print("[yellow]⚠️ La API respondió, pero no devolvió ningún modelo. Revisa tu API Key.[/yellow]")
        else:
            console.print(table)

        if found_imagen:
            console.print("\n[bold green]✅ ¡MODELO DE IMAGEN ENCONTRADO![/bold green]")
            console.print("Copia el ID exacto resaltado en amarillo y actualiza 'google_ai_service.py'.")
        else:
            console.print("\n[bold red]🚫 NO se encontraron modelos 'Imagen' en tu cuenta.[/bold red]")
            console.print("Esto confirma que tu API Key (Free Tier) aún no tiene acceso a generación de imágenes.")
            console.print("👉 [bold white]Solución:[/bold white] Debemos implementar el Fallback a OpenAI DALL-E 3 ahora mismo.")

    except Exception as e:
        console.print(f"[red]❌ Error crítico conectando:[/red] {str(e)}")

if __name__ == "__main__":
    list_available_models()
