# ============================================================
#  BOT TRADER GPT — imagen para correr en el VPS (EasyPanel)
#  Conecta al contenedor MT5 (servicio "mt5") por el puente 8001.
# ============================================================
FROM python:3.11-slim

# Zona horaria y certificados
ENV PYTHONUNBUFFERED=1 TZ=America/Lima

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Corre el bot en bucle (analiza cada cierre de vela de 15M)
CMD ["python", "main.py", "--loop"]
