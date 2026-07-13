# ============================================================
#  DEMO: envia una senal de EJEMPLO a Telegram para ver el formato.
#  (No es una senal real; sirve solo para probar la conexion.)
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
from whatsapp_green import enviar_whatsapp

# Senal de ejemplo (numeros ilustrativos, coherentes con el oro actual)
senal = {
    "direccion": "compra",
    "score": 94,
    "confianza": "MUY ALTA",
    "entrada": 4542.00,
    "sl": 4524.00,
    "tp1": 4560.00,
    "tp2": 4578.00,
    "desglose": {"tendencia": 30, "estructura": 35, "volumen": 1,
                 "liquidez": 5, "noticias": 5, "sr": 18},
    "razon": ("Tendencia 4H alcista (fuerte). Confirmacion 1H alcista (fuerte). "
              "Entrada 15M: BOS alcista (continuacion). Volumen alto. "
              "Sin noticias de alto impacto USD. Soporte cercano: 4528."),
}

ny = datetime.now(ZoneInfo(getattr(config, "ZONA_HORARIA", "America/New_York")))
cuerpo = formatear_mensaje(senal, hora_ny=ny.strftime("%H:%M"),
                           fecha=ny.strftime("%Y-%m-%d"))
mensaje = "🧪 EJEMPLO (no es una señal real, solo para ver el formato)\n\n" + cuerpo

import config
canal = str(getattr(config, "CANAL_AVISO", "telegram")).lower()
if canal == "whatsapp":
    ok = enviar_whatsapp(mensaje)
elif canal == "ambos":
    ok = enviar_whatsapp(mensaje) or enviar_telegram(mensaje)
else:
    ok = enviar_telegram(mensaje)
print("Demo enviada:", "OK" if ok else "FALLO")
