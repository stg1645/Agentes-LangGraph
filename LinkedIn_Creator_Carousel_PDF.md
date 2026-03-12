# LinkedIn Creator - Sistema de Carousels PDF

## Descripción General

Sistema de generación de carousels de LinkedIn en formato PDF usando una arquitectura híbrida:
- **IA (Google Imagen 4)**: Generación de imágenes temáticas por slide
- **HTML+CSS+Python**: Renderizado profesional del texto y layout

---

## Arquitectura

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Carrousel PDF (HTML+CSS)                         │
├─────────────────────────────────────────────────────────────────────┤
│  Slide 1  │  Slide 2  │  Slide 3  │  Slide 4  │  Slide 5          │
│  [IMAGEN] │  [IMAGEN] │  [IMAGEN] │  [IMAGEN] │  [IMAGEN]         │
│  (60%)    │  (60%)    │  (60%)    │  (60%)    │  (60%)            │
│  [TEXTO]  │  [TEXTO]  │  [TEXTO]  │  [TEXTO]  │  [TEXTO]          │
│  (40%)    │  (40%)    │  (40%)    │  (40%)    │  (40%)            │
└─────────────────────────────────────────────────────────────────────┘
         │          │          │          │          │
         ▼          ▼          ▼          ▼          ▼
    [Google Imagen] → [Base64] → [Jinja2] → [WeasyPrint] → [PDF] → [S3]
```

---

## Tecnologías Utilizadas

### Backend
- **WeasyPrint 60+**: Conversión HTML → PDF de calidad de impresión
- **Jinja2 3.1+**: Motor de plantillas HTML
- **Pillow 10+**: Procesamiento de imágenes (para compatibilidad)
- **Google AI Studio SDK**: Generación de imágenes Imagen 4

### Frontend (HTML/CSS)
- **CSS Grid/Flexbox**: Layout responsivo
- **@page CSS**: Control de formato de página
- **Base64 Inline**: Embedding de imágenes en HTML

---

## Archivos Modificados

### 1. Dockerfile
**Ubicación**: `/root/fast-api-service/Dockerfile`

**Cambios**: Instalación de dependencias del sistema para WeasyPrint

```dockerfile
# --- INSTALAR DEPENDENCIAS DE SISTEMA PARA WEASYPRINT ---
RUN apt-get update && apt-get install -y \
    build-essential \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-xlib-2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*
```

**Dependencias explicadas**:
- `libcairo2`: Motor de renderizado vectorial
- `libpango-1.0-0`: Renderizado de texto
- `libpangocairo-1.0-0`: Integración Pango + Cairo
- `libgdk-pixbuf-xlib-2.0-0`: Manejo de imágenes (reemplazo obsoleto)

---

### 2. requirements.txt
**Ubicación**: `/root/fast-api-service/requirements.txt`

**Cambios**:
```txt
# Procesamiento de imágenes y PDFs
Pillow>=10.0.0
# HTML a PDF (Generación de carousels profesionales con WeasyPrint)
WeasyPrint>=60.0
Jinja2>=3.1.0
```

---

### 3. tools_image.py
**Ubicación**: `/root/fast-api-service/app/agents/linkedin_creator/tools_image.py`

#### Plantilla HTML CSS

```python
CAROUSEL_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <style>
        @page { size: 1080px 1350px; margin: 0; }
        .slide { width: 1080px; height: 1350px; page-break-after: always; }
        .image-container { width: 100%; height: 60%; }
        .content { padding: 80px; height: 40%; }
        .pill { background: #0a66c2; color: white; border-radius: 50px; }
        h1 { font-size: 64px; color: #1f2937; }
        p { font-size: 38px; color: #4b5563; }
        .footer { position: absolute; bottom: 60px; right: 60px; }
        .progress-bar { position: absolute; bottom: 0; left: 0; height: 20px; }
    </style>
</head>
<body>
    {% for slide in slides %}
    <div class="slide">
        <div class="image-container">
            <img src="{{ slide.image_url }}" />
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
```

#### Función Principal: `create_carousel_pdf`

```python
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
    """
```

**Flujo de ejecución**:
1. Validar entrada (mínimo 2 slides, máximo 10)
2. Para cada slide:
   - Parsear "TÍTULO: Cuerpo"
   - Generar prompt para Google Imagen
   - Obtener imagen base64
   - Agregar a `slides_data`
3. Renderizar HTML con Jinja2
4. Convertir a PDF con WeasyPrint
5. Subir a S3

---

## Uso

### Formato de entrada

```python
from app.agents.linkedin_creator.tools_image import create_carousel_pdf

result = create_carousel_pdf(
    topic="Python Developer 2024",
    slides_content=[
        "Master Async/Await: Control total de la asincronía en Python",
        "Type Hints Avanzados: TypeGuard, TypeVar y generics",
        "Decoradores Expertos: Funciones de orden superior",
        "Context Managers: with statements personalizados",
        "Data Classes: Alternative constructors"
    ]
)
```

### Salida

```python
"PDF_EXITOSO: https://linkedin-assets-santiago-dev.s3.us-east-1.amazonaws.com/linkedin_creator/pdfs/carousel_pro_1770767446.pdf"
```

---

## Diseño del Carousel

### Layout Split-Card

```
┌─────────────────────────────────────┐
│                                     │
│          IMAGEN (60%)               │
│      (Google Imagen 4)              │
│                                     │
├─────────────────────────────────────┤
│                                     │
│  SLIDE 1/5  │                       │
│             │   TÍTULO (64px)       │
│             │                       │
│             │   Cuerpo (38px)       │
│             │                       │
├─────────────────────────────────────┤
│ DESLIZA ➔      [████████░░░]  1/5  │
│ ( Swipe )       (Progress bar)      │
└─────────────────────────────────────┘
```

### Colores (LinkedIn Brand)

| Elemento | Color Hex | Uso |
|----------|-----------|-----|
| Azul LinkedIn | `#0a66c2` | Píldora, progreso, footer |
| Texto Título | `#1f2937` | Negrito oscuro |
| Texto Cuerpo | `#4b5563` | Gris oscuro |
| Fondo Texto | `#ffffff` | Blanco limpio |
| Fondo Imagen | `#e5e7eb` | Gris claro |

### Tipografía

| Elemento | Tamaño | Peso | Fuente |
|----------|--------|------|--------|
| Título | 64px | 700 | Roboto/Segoe UI |
| Píldora | 28px | 700 | Roboto/Segoe UI |
| Cuerpo | 38px | 400 | Roboto/Segoe UI |
| Footer | 32px | 700 | Roboto/Segoe UI |

---

## Ejemplos de Uso

### Ejemplo 1: Post Técnico (5 slides)

```python
create_carousel_pdf(
    topic="Python Developer 2024",
    slides_content=[
        "Master Async/Await: Control total de la asincronía en Python con ejemplos prácticos",
        "Type Hints Avanzados: TypeGuard, TypeVar y generics para código robusto",
        "Decoradores Expertos: Funciones de orden superior que transforman tu código",
        "Context Managers: with statements personalizados y eficientes",
        "Data Classes: Alternative constructors y métodos personalizados"
    ]
)
```

### Ejemplo 2: Post Motivacional (3 slides)

```python
create_carousel_pdf(
    topic="Carrera en Tech",
    slides_content=[
        "Consistencia vs Motivación: El secreto del éxito a largo plazo",
        "Aprender a Aprender: Cómo dominar nuevas tecnologías rápidamente",
        "Comunidad: Por qué contribuir a código abierto cambia tu carrera"
    ]
)
```

---

## Troubleshooting

### Error: "cannot load library 'libpango-1.0-0'"

**Causa**: Faltan dependencias del sistema para WeasyPrint

**Solución**: Verificar Dockerfile incluye:
```dockerfile
RUN apt-get update && apt-get install -y \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-xlib-2.0-0 \
    && rm -rf /var/lib/apt/lists/*
```

### Error: "ImportError: cannot import name 'IMAGE_TEMPLATES'"

**Causa**: Compatibility issue con `graph.py`

**Solución**: Asegurar que `tools_image.py` incluya:
- `IMAGE_TEMPLATES`
- `classify_post_type()`
- `extract_topic_from_draft()`
- `build_image_prompt_from_template()`

---

## Optimizaciones Futuras

1. **Caching de imágenes**: Reutilizar imágenes generadas para el mismo tema
2. **Template variables**: Permitir personalizar colores y tipografía
3. **DPI configurable**: Ajustar resolución del PDF
4. **Watermark**: Opción para agregar marca de agua
5. **Fallback**: Imágenes placeholder cuando falla la generación

---

## Comparación: PIL vs WeasyPrint

| Característica | PIL/Pillow | WeasyPrint |
|----------------|------------|------------|
| Texto | Pixel-based | Texto real (seleccionable) |
| Fuentes | Debe cargar | CSS font-family |
| Diseño | Código Python | HTML/CSS |
| Mantenibilidad | Baja | Alta |
| Calidad | Buena | Excelente |
| Tamaño PDF | Más pequeño | Ligeramente mayor |
| Depende de | Pillow | Cairo + Pango |

**Elección final**: WeasyPrint por texto real y mantenibilidad.

---

## Versiones

- **v1.0** (Actual): WeasyPrint + HTML+CSS
- **v0.1**: PIL/Pillow (diseño Split-Card)

---

**Autor**: Claude Sonnet 4.5
**Fecha**: 2026-02-10
