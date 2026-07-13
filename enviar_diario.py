import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import config, requests

id_inst = config.GREENAPI_INSTANCE
token   = config.GREENAPI_TOKEN
numero  = config.WHATSAPP_NUMERO
chat_id = numero + "@c.us"

# Enviar el archivo HTML directamente por WhatsApp
url = f"https://7107.api.greenapi.com/waInstance{id_inst}/sendFileByUpload/{token}"

archivo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diario.html")

with open(archivo, "rb") as f:
    r = requests.post(url, data={"chatId": chat_id, "caption": "📊 Diario de Trading - Guardalo en tu celular y abralo con el navegador"},
                      files={"file": ("diario.html", f, "text/html")}, timeout=30)

print("Status:", r.status_code)
print("Respuesta:", r.json())
