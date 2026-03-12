import os
from typing import Optional, Dict, Any
from google import genai
from google.genai import types
from rich.console import Console
from rich.panel import Panel

console = Console()

class GoogleAIService:
    """
    Servicio Google AI actualizado para usar Imagen 4 (SOTA 2026).
    """

    @staticmethod
    def _get_client():
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY no encontrada en .env")
        return genai.Client(api_key=api_key, http_options={'api_version': 'v1beta'})

    @staticmethod
    def generate_image_3(
        prompt: str,
        aspect_ratio: str = "1:1",
        negative_prompt: Optional[str] = None,
        seed: Optional[int] = None,
        person_generation: str = "allow_adult"
    ) -> Dict[str, Any]:
        """
        Genera imagen usando el modelo Imagen 4 detectado en la cuenta.
        """
        # MODELO DETECTADO EN DIAGNÓSTICO
        MODEL_ID = 'imagen-4.0-generate-001'

        console.print(Panel(f"🎨 Generando con {MODEL_ID}\nPrompt: {prompt[:60]}...", style="blue"))

        try:
            client = GoogleAIService._get_client()

            config = types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio=aspect_ratio,
                person_generation=person_generation,
                include_rai_reason=True,
                output_mime_type="image/jpeg"
            )

            # Imagen 4 suele ser más estricto o ignorar seeds si no son compatibles,
            # pero intentaremos pasarlo.
            if seed is not None:
                # Nota: Si falla con seed, quitar esta línea en el futuro
                # config.seed = seed
                pass

            response = client.models.generate_images(
                model=MODEL_ID,
                prompt=prompt,
                config=config
            )

            if not response.generated_images:
                return {"success": False, "error": "No se generaron imágenes", "model": MODEL_ID}

            image_obj = response.generated_images[0]

            return {
                "success": True,
                "image_bytes": image_obj.image.image_bytes,
                "model": MODEL_ID,
                "seed": seed
            }

        except Exception as e:
            error_msg = str(e)
            console.print(f"[red]❌ Error Google GenAI ({MODEL_ID}): {error_msg}[/red]")
            return {"success": False, "error": error_msg, "model": MODEL_ID}

    @staticmethod
    def health_check() -> Dict[str, Any]:
        return {
            "healthy": bool(os.getenv("GOOGLE_API_KEY")),
            "sdk": "google-genai (modern)",
            "method": "generate_images",
            "models": ["imagen-4.0-generate-001"]
        }
