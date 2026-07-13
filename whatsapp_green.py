# ============================================================
#  Envio de mensajes por WhatsApp usando GREEN-API (gratis)
# ============================================================
try:
    import requests
except ImportError:
    requests = None

import config


def enviar_whatsapp(mensaje):
    """Envia 'mensaje' a tu WhatsApp via Green API. Devuelve True si se envio."""
    if requests is None:
        print("[WhatsApp] Falta la libreria 'requests'.")
        return False

    id_inst = getattr(config, "GREENAPI_INSTANCE", "")
    token   = getattr(config, "GREENAPI_TOKEN", "")
    numero  = getattr(config, "WHATSAPP_NUMERO", "")

    if not id_inst or not token or not numero:
        print("[WhatsApp] Falta configuracion (GREENAPI_INSTANCE/TOKEN/NUMERO).")
        return False

    base = f"https://7107.api.greenapi.com/waInstance{id_inst}"

    # Intentamos primero con el chatId normal del numero propio
    # Green API: para enviarte a ti mismo usa el numero@c.us
    chat_id = numero + "@c.us"

    # Endpoint 1: sendMessage normal
    url = f"{base}/sendMessage/{token}"
    payload = {"chatId": chat_id, "message": mensaje}
    try:
        r = requests.post(url, json=payload, timeout=20)
        data = r.json()
        if r.status_code == 200 and data.get("idMessage"):
            print("[WhatsApp] Senal enviada OK via Green API")
            return True
        print(f"[WhatsApp] Intento 1 fallo ({r.status_code}): {data}")
    except Exception as e:
        print(f"[WhatsApp] Error en intento 1: {e}")

    # Endpoint 2: sendMessage con numero en formato alternativo
    chat_id2 = "me"   # algunos clientes Green API aceptan "me" para self
    payload2 = {"chatId": chat_id2, "message": mensaje}
    try:
        r2 = requests.post(url, json=payload2, timeout=20)
        data2 = r2.json()
        if r2.status_code == 200 and data2.get("idMessage"):
            print("[WhatsApp] Senal enviada OK (endpoint 2)")
            return True
        print(f"[WhatsApp] Intento 2 fallo ({r2.status_code}): {data2}")
    except Exception as e:
        print(f"[WhatsApp] Error en intento 2: {e}")

    return False
