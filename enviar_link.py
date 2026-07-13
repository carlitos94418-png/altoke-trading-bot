import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from whatsapp_green import enviar_whatsapp
ok = enviar_whatsapp(
    "📊 DIARIO DE TRADING\n\n"
    "Abre este link en tu celular\n"
    "(mismo WiFi que tu PC):\n\n"
    "http://192.168.1.12:8082/diario.html\n\n"
    "✅ Registra trades y ve estadisticas."
)
print("Link enviado:", "OK" if ok else "FALLO")
