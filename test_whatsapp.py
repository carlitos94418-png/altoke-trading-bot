import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from whatsapp_green import enviar_whatsapp
ok = enviar_whatsapp("Prueba BOT TRADER GPT: WhatsApp conectado via Green API. Las senales de ORO llegaran aqui.")
print("Resultado:", "OK" if ok else "FALLO")
