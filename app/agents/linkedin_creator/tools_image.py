"""
Herramientas de generación de imágenes para LinkedIn Creator.
HTML+CSS PDF GENERATION: Diseño profesional con texto real (Cero alucinaciones).
Estilo: Sahil Bloom / Justin Welsh - Viral LinkedIn Carousels.
"""

import os
import time
import logging
import io
import base64
from typing import Optional, List
from langchain_core.tools import tool
from jinja2 import Environment, BaseLoader
from weasyprint import HTML

# Importar servicios
from app.services.aws_s3 import S3Service
from app.services.google_ai_service import GoogleAIService

logger = logging.getLogger(__name__)


# =============================================================================
# PLANTILLA HTML CSS (Estilo Sahil Bloom / Justin Welsh)
# =============================================================================
CAROUSEL_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        /* Reset y configuración base */
        * { box-sizing: border-box; margin: 0; padding: 0; }

        @page { size: 1080px 1350px; margin: 0; }

        body {
            margin: 0;
            font-family: 'Roboto', 'Helvetica Neue', Arial, sans-serif;
            background: #f3f4f6;
        }

        .slide {
            width: 1080px;
            height: 1350px;
            position: relative;
            page-break-after: always;
            background: white;
            overflow: hidden;
        }

        .image-container {
            width: 100%;
            height: 60%;
            background: #e5e7eb;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .image-container img {
            width: 100%;
            height: 100%;
            object-fit: cover;
        }

        .content {
            padding: 80px;
            height: 40%;
            box-sizing: border-box;
            display: flex;
            flex-direction: column;
            justify-content: flex-start;
        }

        .pill {
            background: #0a66c2;
            color: white;
            padding: 12px 40px;
            border-radius: 50px;
            font-size: 28px;
            font-weight: 700;
            display: inline-block;
            margin-bottom: 40px;
            align-self: flex-start;
        }

        h1 {
            font-size: 64px;
            margin: 0 0 30px 0;
            color: #1f2937;
            line-height: 1.15;
            font-weight: 700;
            word-wrap: break-word;
        }

        p {
            font-size: 38px;
            color: #4b5563;
            line-height: 1.5;
            word-wrap: break-word;
        }

        .footer {
            position: absolute;
            bottom: 60px;
            right: 60px;
            font-size: 32px;
            color: #0a66c2;
            font-weight: 700;
        }

        .progress-bar {
            position: absolute;
            bottom: 0;
            left: 0;
            height: 20px;
            background: #0a66c2;
        }
    </style>
</head>
<body>
    {% for slide in slides %}
    <div class="slide">
        <div class="image-container">
            <img src="{{ slide.image_url }}" alt="{{ slide.title }}" />
        </div>
        <div class="content">
            <div class="pill">SLIDE {{ loop.index }} / {{ slides|length }}</div>
            <h1>{{ slide.title }}</h1>
            <p>{{ slide.body }}</p>
        </div>
        {% if not loop.last %}
        <div class="footer">DESLIZA ➔</div>
        {% endif %}
        <div class="progress-bar" style="width: {{ (loop.index / slides|length) * 100 }}%;"></div>
    </div>
    {% endfor %}
</body>
</html>
"""


# =============================================================================
# HERRAMIENTA PRINCIPAL: HTML-PDF GENERATOR
# =============================================================================
@tool
def create_carousel_pdf(
    topic: str,
    slides_content: List[str],
    s3_folder: str = "linkedin_creator/pdfs"
) -> str:
    """
    Genera un Carrusel Profesional usando HTML+CSS (WeasyPrint).

    Arquitectura:
    1. Google Imagen genera las imágenes (sin texto) - 1:1 ratio
    2. Las imágenes se convierten a base64 inline (para WeasyPrint)
    3. Jinja2 renderiza la plantilla HTML con los datos
    4. WeasyPrint convierte HTML a PDF de calidad de impresión
    5. Se sube a S3

    Ventajas:
    - Texto real (seleccionable, nítido, copiable)
    - Diseño definido con CSS (Grid, Flexbox)
    - Control total sobre el layout
    - 0 alucinaciones de texto
    - Estilo Sahil Bloom / Justin Welsh

    Args:
        topic: Tema general del carrusel
        slides_content: Lista ["TÍTULO: Cuerpo", ...]
        s3_folder: Carpeta en S3 para el PDF

    Returns:
        str: "PDF_EXITOSO: <url>" o "ERROR: <mensaje>"
    """
    print(f"📄 [HTML-PDF] Generando carrusel para: {topic}")
    print(f"   Slides: {len(slides_content)}")

    if not slides_content or len(slides_content) < 2:
        return "ERROR_FALLO: Se requieren al menos 2 slides para un carrusel"

    if len(slides_content) > 10:
        print(f"⚠️ Máximo 10 slides. Ajustando de {len(slides_content)} a 10.")
        slides_content = slides_content[:10]

    slides_data: List[dict] = []

    for i, content in enumerate(slides_content):
        # Parsear contenido: "TITULO: Cuerpo"
        parts = content.split(":", 1)
        title = parts[0].strip() if len(parts) > 1 else topic
        body = parts[1].strip() if len(parts) > 1 else content

        print(f"   🎨 Slide {i+1}: '{title}'")

        # 1. Generar imagen con Google Imagen (sin texto)
        prompt = (
            f"A high quality 3D render or minimal vector illustration representing '{title}'. "
            f"Context: {topic}. "
            f"Style: Premium 3D icon, isometric style, clean white background, "
            f"soft lighting, tech corporate colors (Blue, White, Grey). "
            f"Object centered. High detail. 8k resolution. Photorealistic."
        )

        res = GoogleAIService.generate_image_3(
            prompt=prompt,
            aspect_ratio="1:1",
            seed=int(time.time()) + i,
            negative_prompt="text, words, letters, characters, logo, brand, watermark"
        )

        # 2. Convertir imagen a base64 inline (para WeasyPrint)
        image_url = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBqFDBQhRYTACgcwV0cuM0bHx/9oADAMBAAIRAxEAPwD/9g=="
        # Fallback: imagen en blanco

        if res.get("success") and res.get("image_bytes"):
            try:
                img_bytes = res.get("image_bytes")
                img_b64 = base64.b64encode(img_bytes).decode("utf-8")
                image_url = f"data:image/jpeg;base64,{img_b64}"
                print(f"   ✅ Imagen convertida a base64")
            except Exception as e:
                print(f"   ⚠️ Error convirtiendo a base64: {e}")
        else:
            print(f"   ⚠️ Falló generación imagen, usando fallback")

        slides_data.append({
            "title": title,
            "body": body,
            "image_url": image_url
        })

    # 3. Renderizar HTML con Jinja2
    print("🖨️ Renderizando HTML...")
    env = Environment(loader=BaseLoader())
    template = env.from_string(CAROUSEL_TEMPLATE)
    html_content = template.render(slides=slides_data)

    # 4. Convertir a PDF con WeasyPrint
    print("🖨️ Generando PDF...")
    try:
        pdf_bytes = HTML(string=html_content, base_url="/app").write_pdf()

        if not pdf_bytes or len(pdf_bytes) == 0:
            return "ERROR_FALLO: WeasyPrint no devolvió PDF"

        print(f"   📦 PDF generado: {len(pdf_bytes):,} bytes")

        # 5. Subir a S3
        filename = f"carousel_pro_{int(time.time())}.pdf"
        s3_res = S3Service.upload_file_bytes(
            file_bytes=pdf_bytes,
            folder=s3_folder,
            custom_filename=filename,
            content_type="application/pdf"
        )

        if s3_res.get("success"):
            return f"PDF_EXITOSO: {s3_res.get('url')}"

        return f"ERROR_S3: {s3_res.get('error')}"

    except Exception as e:
        return f"ERROR_CRITICO: {str(e)}"


# =============================================================================
# COMPATIBILIDAD: TEMPLATES Y UTILIDADES PARA graph.py
# =============================================================================
IMAGE_TEMPLATES = {
    "listicle_carousel": {
        "name": "Listicle / Carousel",
        "prompt_template": """A professional abstract background for a LinkedIn carousel-style graphic about "{topic}".

Style: Modern corporate minimalist.
Colors: Deep Navy Blue, Charcoal Gray with Gold or Teal accents.
Composition: Plenty of negative space in the center for text overlay.
Elements: Subtle geometric shapes, soft gradients, professional lighting.

NO TEXT, NO NUMBERS, NO WRITING on the image. Just the background art."""
    },
    "tutorial_infographic": {
        "name": "Tutorial / Infographic",
        "prompt_template": """A step-by-step infographic background explaining "{topic}".

Visual structure:
- Vertical timeline or flowchart layout
- 5-7 connected stages showing progression
- connecting arrows showing flow
- Color palette: professional blue gradient or teal-to-cyan
- Clean vector-style illustrations

NO TEXT, NO NUMBERS, NO WRITING. Just the background art."""
    },
    "opinion_quote": {
        "name": "Opinion / Quote Card",
        "prompt_template": """A minimalist LinkedIn quote card background featuring a quote about "{topic}".

Visual structure:
- Extremely minimal design
- Dark background (charcoal or deep blue) or subtle gradient
- Large elegant serif typography for the quote
- Subtle text pattern or abstract shape in background

NO TEXT, NO NUMBERS, NO WRITING. Just the background art."""
    },
    "data_statistics": {
        "name": "Data / Statistics",
        "prompt_template": """A data visualization graphic showing key statistics about "{topic}".

Visual structure:
- Professional bar chart, pie chart, or growth trend visualization
- Large prominent statistics
- Clean comparison visuals
- Dark theme with neon accent colors (electric blue, lime green, orange)

NO TEXT, NO NUMBERS, NO WRITING. Just the background art."""
    },
    "compare_contrast": {
        "name": "Compare / Contrast",
        "prompt_template": """A before-and-after or comparison graphic contrasting two approaches to "{topic}".

Visual structure:
- Split screen layout (left vs right) or vertical comparison
- Clear "BEFORE" and "AFTER" labels
- Two distinct visual styles to show difference

NO TEXT, NO NUMBERS, NO WRITING. Just the background art."""
    }
}


def classify_post_type(draft_text: str) -> tuple:
    """Clasifica el tipo de post basado en su contenido para seleccionar el template."""
    import re
    draft_lower = draft_text.lower()

    if any(word in draft_lower for word in ['los 5', 'los 10', 'top', 'mejores', 'mejor', 'rank']):
        return "listicle_carousel", IMAGE_TEMPLATES["listicle_carousel"]

    if any(word in draft_lower for word in ['paso', 'pasos', 'como', 'tutorial', 'guía', 'guide', 'steps']):
        return "tutorial_infographic", IMAGE_TEMPLATES["tutorial_infographic"]

    if any(word in draft_lower for word in ['opinión', 'opinion', 'personal', 'creo', 'siempre', 'nunca', 'deberías']):
        return "opinion_quote", IMAGE_TEMPLATES["opinion_quote"]

    if any(word in draft_lower for word in ['estadísticas', 'datos', 'porcentaje', '%', 'millones', 'billones', 'growth', 'increase']):
        return "data_statistics", IMAGE_TEMPLATES["data_statistics"]

    if any(word in draft_lower for word in ['vs', 'contra', 'diferencia', 'mejor que', 'antes', 'después', 'comparison']):
        return "compare_contrast", IMAGE_TEMPLATES["compare_contrast"]

    if any(word in draft_lower for word in ['arquitectura', 'sistema', 'flujograma', 'proceso', 'procesos', 'fundamentos']):
        return "concept_diagram", IMAGE_TEMPLATES["listicle_carousel"]

    if any(word in draft_lower for word in ['carrera', 'trabajo', 'profesional', 'éxito', 'goals', 'lograr', 'aspiraciones']):
        return "motivational_career", IMAGE_TEMPLATES["listicle_carousel"]

    return "listicle_carousel", IMAGE_TEMPLATES["listicle_carousel"]


def extract_topic_from_draft(draft_text: str) -> str:
    """Extrae el tema principal del borrador del post."""
    import re
    draft_lower = draft_text.lower()

    match = re.search(r'los\s+\d+\s+(mejores|mejor)\s+(.+?)(?:\n|\.|$)', draft_lower)
    if match:
        topic = match.group(2).strip()
        return topic.title()

    match = re.search(r'\*\*(.+?)\*\*', draft_text)
    if match:
        return match.group(1).strip()

    first_line = draft_text.split('\n')[0].strip()
    clean = re.sub(r'[^\w\s]', '', first_line)[:100]
    return clean.strip() if clean else "Professional Content"


def build_image_prompt_from_template(template: dict, draft_text: str, custom_topic: str = None) -> str:
    """Construye un prompt optimizado usando un template predefinido."""
    import re

    topic = custom_topic or extract_topic_from_draft(draft_text)
    num_points = 5
    num_match = re.search(r'(\d+)\s*(mejores|mejor|top|pasos|tips)', draft_text.lower())
    if num_match:
        num_points = int(num_match.group(1))

    topic_title = topic.upper()
    prompt = template["prompt_template"].format(
        topic=topic,
        topic_title=topic_title,
        num_points=num_points
    )

    return prompt.strip()


# =============================================================================
# COMPATIBILIDAD: OTRAS HERRAMIENTAS
# =============================================================================
@tool
def generate_image_with_google(
    prompt: str,
    aspect_ratio: str = "4:3",
    negative_prompt: Optional[str] = None,
    seed: Optional[int] = None,
    s3_folder: str = "linkedin_creator/images"
) -> str:
    """Genera una imagen con Google Imagen (mantenida para otros usos)."""
    print(f"🎨 [Imagen] Generando con Google Imagen 3...")
    print(f"   Prompt: {prompt[:80]}{'...' if len(prompt) > 80 else ''}")

    try:
        result = GoogleAIService.generate_image_3(
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            negative_prompt=negative_prompt,
            seed=seed
        )

        if not result.get("success"):
            return f"ERROR_FALLO: {result.get('error')}"

        image_bytes = result.get("image_bytes")
        if not image_bytes:
            return "ERROR_FALLO: No se recibieron bytes de imagen"

        timestamp = int(time.time())
        filename = f"linkedin_google_{result.get('seed', timestamp)}.jpg"

        s3_res = S3Service.upload_file_bytes(
            file_bytes=image_bytes,
            folder=s3_folder,
            custom_filename=filename,
            content_type="image/jpeg"
        )

        if s3_res.get("success"):
            return f"RESULTADO_EXITOSO: {s3_res.get('url')}"
        return f"ERROR_FALLO: S3 - {s3_res.get('error')}"

    except Exception as e:
        return f"ERROR_FALLO: {str(e)}"


@tool
def health_check_image_services() -> str:
    """Verifica el estado de los servicios de imagen."""
    print("🔍 [Imagen] Verificando servicios...")
    google_health = GoogleAIService.health_check()
    google_status = "healthy" if google_health["healthy"] else "unconfigured"

    s3_bucket = os.getenv("S3_BUCKET_NAME")
    s3_status = "healthy" if s3_bucket else "unconfigured"

    report = (
        f"🔍 ESTADO DE SERVICIOS DE IMAGEN\n\n"
        f"🎨 Google Imagen 3:\n"
        f"  Status: {google_status}\n"
        f"  API Key: {'✅' if google_health['api_key_configured'] else '❌'} Configurada\n\n"
        f"📦 AWS S3:\n"
        f"  Status: {s3_status}\n"
        f"  Bucket: {s3_bucket or 'No configurado'}\n\n"
    )

    if google_status == "healthy" and s3_status == "healthy":
        report += "✅ Todos los servicios están operativos"
    else:
        report += "⚠️ Algunos servicios requieren configuración"

    return report
