# ============================================================
#  BOT TRADER GPT  -  Configuracion central
#  (Edita SOLO este archivo para ajustar el bot)
# ============================================================
import os

# --- Activo a analizar ---
ACTIVO = "GC=F"                 # Oro (futuros) en yfinance.  XAUUSD=X NO sirve bien.
NOMBRE_ACTIVO = "ORO (XAU/USD)"

# --- PARES a operar (multi-par) ---
# El bot analiza y opera CADA par de esta lista, de forma independiente.
#   mt5      = nombre del simbolo en el broker (XM: "GOLD", "EURUSD", ...)
#   yahoo    = ticker de respaldo (solo si no hay MT5)
#   etiqueta = como se muestra en el mensaje/panel
#   digits   = decimales del precio (oro=2, forex=5)  -> clave para SL/TP correctos
PARES = [
    {"mt5": "GOLD",   "yahoo": "GC=F",     "nombre": "ORO (XAU/USD)", "etiqueta": "XAU/USD", "digits": 2},
    {"mt5": "EURUSD", "yahoo": "EURUSD=X", "nombre": "EUR/USD",       "etiqueta": "EUR/USD", "digits": 5},
]

# --- Fuente de datos ---
# "mt5"   = precios REALES de tu broker (requiere MetaTrader 5 abierto)  <-- ACTUAL
# "yahoo" = internet (Yahoo Finance), no necesita MT5
FUENTE_DATOS = "mt5"
SIMBOLO_MT5  = "GOLD"           # nombre del oro en tu broker (XM = "GOLD")

# --- Temporalidades (estrategia multi-marco) ---
TF_TENDENCIA    = "4h"          # tendencia principal (se deriva del 1H)
TF_CONFIRMACION = "1h"          # confirmacion de la direccion
TF_ENTRADA      = "15m"         # marco de ENTRADA (gatillo preciso)
PERIODO_HTF     = "6mo"         # historico para 1H y 4H (suficiente p/ EMA200)
PERIODO_ENTRADA = "1mo"         # historico para 15M (yfinance permite max 60d)

# ============================================================
#  EJECUCION AUTOMATICA EN MT5
# ============================================================
# True  = el bot abre y gestiona ordenes solo en MT5
# False = solo envia señales por WhatsApp (modo anterior)
AUTO_EJECUTAR     = True
CUENTA_AUTORIZADA = 168819935   # SOLO opera en esta cuenta demo (seguridad)

# --- Puente MT5 para Linux/VPS (contenedor gmag11/metatrader5_vnc) ---
# Se lee de una VARIABLE DE ENTORNO para no tocar este archivo:
#   - Laptop/Windows: la variable NO existe -> "" -> usa MetaTrader5 nativo.
#   - VPS (EasyPanel): se pone MT5_BRIDGE_HOST=mt5 -> usa el puente mt5linux.
MT5_BRIDGE_HOST = os.environ.get("MT5_BRIDGE_HOST", "")
MT5_BRIDGE_PORT = int(os.environ.get("MT5_BRIDGE_PORT", "8001"))

# --- Umbral minimo de score para emitir senal ---
# 90 = validado en backtest out-of-sample (PF ~1.9, winrate ~65%).
# Baja a 85 si quieres mas senales (mas cantidad, algo menos calidad).
SCORE_MINIMO = 80               # solo avisa si el score es MAYOR a este valor

# --- LONG / SHORT ---
# ENABLE_SHORTS controla si el bot tambien opera VENTAS (shorts).
#   False = SOLO COMPRAS (long only). Exige tendencia 4H alcista.   <-- ACTUAL
#   True  = COMPRAS y VENTAS (4H alcista -> long, 4H bajista -> short).
# Arquitectura lista: cambia a True para reactivar shorts en el futuro.
ENABLE_SHORTS = True

# --- Filtro horario ---
# True  = solo envia en la sesion HORARIO_INICIO-HORARIO_FIN (NY).
# False = analiza y envia las 24 horas (mercado 24/5).   <-- ACTUAL
FILTRO_HORARIO = False
HORARIO_INICIO = 8              # 08:00 NY (incluido)
HORARIO_FIN    = 12             # 12:00 NY (no incluido)
ZONA_HORARIA   = "America/New_York"

# --- Modo continuo: cada cuantos minutos revisa el mercado ---
INTERVALO_REVISION_MIN = 15

# --- Riesgo en USD por trade (para calculos de P&L en reportes) ---
RIESGO_USD_POR_TRADE = 100      # cuanto arriesgas por operacion en USD

# --- Gestion de riesgo (en multiplos de ATR) ---
ATR_PERIODO = 14
ATR_SL  = 1.5                   # Stop Loss  = 1.5 x ATR
ATR_TP1 = 1.5                   # Take Profit 1 = 1.5 x ATR  (RR ~1:1)
ATR_TP2 = 3.0                   # Take Profit 2 = 3.0 x ATR  (RR ~1:2)

# --- Noticias economicas ---
NOTICIAS_VENTANA_HORAS = 2.0    # margen antes/despues de una noticia de alto impacto
NOTICIAS_MONEDAS = ("USD",)     # el oro se cotiza en USD -> vigilamos noticias USD

# --- Filtro de frecuencia (anti-spam / evitar senales repetidas) ---
# COOLDOWN_HORAS: tras enviar una compra, no enviar otra en N horas.
# EXPIRACION_HORAS: si la operacion no toca TP1 ni SL en N horas, expira
#                   (se considera cerrada y se libera para nuevas senales).
COOLDOWN_HORAS = 4
EXPIRACION_HORAS = 48

# ============================================================
#  Canal de avisos:
#   "telegram"  -> solo Telegram
#   "whatsapp"  -> solo WhatsApp (Green API)
#   "ambos"     -> Telegram + WhatsApp al mismo tiempo
# ============================================================
CANAL_AVISO = "whatsapp"   # solo WhatsApp (Green API)

# ============================================================
#  GREEN API (WhatsApp) - gratis, confiable
# ============================================================
GREENAPI_INSTANCE = "7107643536"
# La clave secreta se lee de una VARIABLE DE ENTORNO (no va en el codigo/repo).
# En el VPS: agregar GREENAPI_TOKEN=... en Entorno. En la laptop se puede setear igual.
GREENAPI_TOKEN    = os.environ.get("GREENAPI_TOKEN", "")
WHATSAPP_NUMERO   = "51932991958"   # numero destino donde llegan las senales

# ============================================================
#  TELEGRAM (RECOMENDADO - gratis, instantaneo, nunca cambia)
# ------------------------------------------------------------
#  PASOS (una sola vez):
#   1) En Telegram busca  @BotFather  y escribe:  /newbot
#      Ponle un nombre y un usuario -> te da un TOKEN. Pegalo abajo.
#   2) Abre tu bot (link t.me/tu_bot que te da BotFather) y mandale "hola".
#   3) Corre en la terminal:  python main.py --chatid
#      Te muestra tu chat_id -> pegalo abajo (o el bot lo detecta solo).
# ============================================================
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")   # secreto -> variable de entorno
TELEGRAM_CHAT_ID = "8097659430"

# ============================================================
#  WhatsApp (CallMeBot)  -  alternativa (inestable, opcional)
# ------------------------------------------------------------
#   1) Agrega el numero  +34 623 78 64 49  a tus contactos.
#   2) Enviale por WhatsApp:  I allow callmebot to send me messages
#   3) Te responde con tu APIKEY -> pegala abajo.
# ============================================================
# WHATSAPP_NUMERO ya definido arriba con Green API
WHATSAPP_APIKEY = ""            # CallMeBot (no se usa, Green API reemplaza esto)
