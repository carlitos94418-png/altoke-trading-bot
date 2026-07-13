# ============================================================
#  Envio de mensajes por WhatsApp usando CallMeBot (gratis)
# ============================================================
try:
    import requests
except ImportError:
    requests = None

import config


def enviar_whatsapp(mensaje):
    """Envia 'mensaje' al WhatsApp configurado. Devuelve True si se envio."""
    if not config.WHATSAPP_NUMERO or not config.WHATSAPP_APIKEY:
        print("[WhatsApp] No configurado (falta numero o apikey en config.py). "
              "Mensaje NO enviado.")
        return False

    if requests is None:
        print("[WhatsApp] Falta la libreria 'requests' (pip install requests).")
        return False

    url = "https://api.callmebot.com/whatsapp.php"
    params = {
        "phone": config.WHATSAPP_NUMERO,
        "text": mensaje,
        "apikey": config.WHATSAPP_APIKEY,
    }
    try:
        r = requests.get(url, params=params, timeout=20)
        if r.status_code == 200:
            print("[WhatsApp] Senal enviada OK")
            return True
        print(f"[WhatsApp] Error {r.status_code}: {r.text[:200]}")
        return False
    except Exception as e:
        print(f"[WhatsApp] Fallo el envio: {e}")
        return False
