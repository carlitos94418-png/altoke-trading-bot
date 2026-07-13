# ============================================================
#  Envio de mensajes por TELEGRAM (gratis, instantaneo)
# ============================================================
try:
    import requests
except ImportError:
    requests = None

import config

API = "https://api.telegram.org/bot{token}/{metodo}"


def _token():
    return str(config.TELEGRAM_TOKEN).strip()


def detectar_chat_id():
    """Busca tu chat_id en los mensajes recientes que le enviaste al bot."""
    if requests is None or not _token():
        return None
    try:
        r = requests.get(API.format(token=_token(), metodo="getUpdates"), timeout=15)
        data = r.json()
    except Exception:
        return None
    if not data.get("ok"):
        return None
    ids = []
    for upd in data.get("result", []):
        msg = upd.get("message") or upd.get("edited_message") or {}
        chat = msg.get("chat") or {}
        if "id" in chat:
            ids.append(chat["id"])
    return ids[-1] if ids else None


def enviar_telegram(mensaje):
    """Envia 'mensaje' a tu Telegram. Devuelve True si se envio."""
    if requests is None:
        print("[Telegram] Falta la libreria 'requests' (pip install requests).")
        return False
    if not _token():
        print("[Telegram] No configurado: falta TELEGRAM_TOKEN en config.py.")
        return False

    chat_id = str(config.TELEGRAM_CHAT_ID).strip()
    if not chat_id:
        # Intenta detectarlo solo
        cid = detectar_chat_id()
        if cid:
            chat_id = str(cid)
            print(f"[Telegram] chat_id detectado automaticamente: {chat_id}")
            print("           (Pegalo en config.py como TELEGRAM_CHAT_ID para fijarlo.)")
        else:
            print("[Telegram] No encuentro tu chat_id. Escribele primero un "
                  "mensaje a tu bot en Telegram y reintenta.")
            return False

    try:
        r = requests.post(
            API.format(token=_token(), metodo="sendMessage"),
            data={"chat_id": chat_id, "text": mensaje},
            timeout=20,
        )
        if r.status_code == 200 and r.json().get("ok"):
            print("[Telegram] Senal enviada OK")
            return True
        print(f"[Telegram] Error {r.status_code}: {r.text[:200]}")
        return False
    except Exception as e:
        print(f"[Telegram] Fallo el envio: {e}")
        return False
