# ============================================================
#  DEMO: envia una senal de VENTA (SHORT) de ejemplo a Telegram.
#  (No es real; muestra el formato de un short en mercado bajista.)
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from datetime import datetime
from zoneinfo import ZoneInfo

import config
from signal_builder import formatear_mensaje
from telegram_bot import enviar_telegram

# Senal SHORT de ejemplo (numeros coherentes con el oro bajista actual ~4472)
senal = {
    "direccion": "venta",
    "score": 92,
    "confianza": "MUY ALTA",
    "entrada": 4472.00,
    "sl": 4487.00,
    "tp1": 4457.00,
    "tp2": 4442.00,
    "desglose": {"tendencia": 30, "estructura": 35, "volumen": 1,
                 "liquidez": 5, "noticias": 5, "sr": 16},
    "razon": ("Tendencia 4H bajista (fuerte). Confirmacion 1H bajista (fuerte). "
              "Entrada 15M: BOS bajista (continuacion). Volumen ok. "
              "Sin noticias de alto impacto USD. Resistencia cercana: 4488."),
}

ny = datetime.now(ZoneInfo(getattr(config, "ZONA_HORARIA", "America/New_York")))
cuerpo = formatear_mensaje(senal, hora_ny=ny.strftime("%H:%M"),
                           fecha=ny.strftime("%Y-%m-%d"))
mensaje = "🧪 EJEMPLO (no es una señal real, solo para ver el formato de VENTA)\n\n" + cuerpo

ok = enviar_telegram(mensaje)
print("Demo SHORT enviada:", "OK" if ok else "FALLO")
