# Usar imagen ligera de Python
FROM python:3.10-slim

# --- NUEVO: INSTALAR NODE.JS Y CLAUDE CODE ---
# 1. Instalamos curl y git (necesarios para bajar Node y para que Claude use git)
# 2. Bajamos e instalamos Node.js v20 (LTS)
# 3. Instalamos Claude Code globalmente
RUN apt-get update && apt-get install -y \
    curl \
    git \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && npm install -g @anthropic-ai/claude-code \
    && rm -rf /var/lib/apt/lists/*
# ---------------------------------------------

# --- INSTALAR DEPENDENCIAS DE SISTEMA PARA WEASYPRINT ---
# WeasyPrint necesita Pango y Cairo para renderizar PDFs
# Nota: libgdk-pixbuf2.0-0 está obsoleto, usamos libgdk-pixbuf-xlib-2.0-0
RUN apt-get update && apt-get install -y \
    build-essential \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-xlib-2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*
# --------------------------------------------------------

# Establecer directorio de trabajo
WORKDIR /app

# Evitar que Python genere archivos .pyc y buffer de salida
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# Instalar dependencias Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- NUEVO: COPIAR EL CEREBRO DE CLAUDE ---
COPY CLAUDE.md .
# ------------------------------------------

# Copiar el código de la aplicación
COPY ./app ./app

# Exponer el puerto (interno del contenedor)
EXPOSE 8000

# Comando para correr la app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
