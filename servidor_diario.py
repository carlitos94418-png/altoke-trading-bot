#!/usr/bin/env python3
"""
Servidor API + estaticos para el Diario de Trading — BOT TRADER GPT
Puerto: 8082

FIXES PERMANENTES:
  1. Conexión MT5 PERSISTENTE — no inicializa/cierra en cada request (evita -6)
  2. Watchdog de túnel — detecta cambio de URL y redespliega automáticamente
  3. Reintentos con backoff — si MT5 no responde, reintenta antes de rendirse
"""
import os, sys, json, time, datetime, threading, re, subprocess
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORT     = 8082
BASE     = os.path.dirname(os.path.abspath(__file__))
PAUSA_FILE = os.path.join(BASE, "estado_bot_ui.json")
CF_LOG   = os.path.join(os.environ.get("TEMP", "C:\\Temp"), "cf_tunnel.log")
HTML_BOT = os.path.join(BASE, "publicar-bot", "index.html")
TUNNEL_FILE = os.path.join(BASE, "tunnel_url.txt")

import base64

sys.path.insert(0, BASE)
import config
from mt5_conn import get_mt5, mt5_disponible

MT5_OK = mt5_disponible()
mt5 = get_mt5()                 # nativo (laptop) o puente mt5linux (VPS)
if mt5 is None:
    MT5_OK = False

# ¿Corremos contra el puente (VPS) o MT5 nativo (laptop)?
_EN_PUENTE = bool(str(getattr(config, "MT5_BRIDGE_HOST", "") or "").strip())

# Proteccion por usuario/contrasena (solo si se definen en el entorno del VPS)
DIARIO_USER = os.environ.get("DIARIO_USER", "")
DIARIO_PASS = os.environ.get("DIARIO_PASS", "")

# ══════════════════════════════════════════════════════════════
#  CONEXIÓN MT5 PERSISTENTE
#  - Se inicializa UNA sola vez al arrancar el servidor
#  - Si se pierde la conexión, se reintenta automáticamente
#  - Nunca llama mt5.shutdown() entre requests
# ══════════════════════════════════════════════════════════════
_MT5_LOCK      = threading.Lock()
_mt5_conectado = False

def _ini():
    """Devuelve True si MT5 está listo. Reintenta si es necesario."""
    global _mt5_conectado
    if not MT5_OK or mt5 is None:
        return False
    with _MT5_LOCK:
        # Verificar si la conexión sigue viva
        if _mt5_conectado:
            try:
                if mt5.account_info() is not None:
                    return True
            except Exception:
                pass
            # Conexión perdida — resetear
            _mt5_conectado = False
            # En el PUENTE la terminal es compartida con el bot: NO cerrarla.
            if not _EN_PUENTE:
                try: mt5.shutdown()
                except Exception: pass
                time.sleep(0.5)

        # Intentar conectar (hasta 5 veces con 2s de espera)
        for intento in range(5):
            try:
                if mt5.initialize():
                    if mt5.account_info() is not None:
                        _mt5_conectado = True
                        return True
                    # initialize() OK pero account_info() falla aún
                    if not _EN_PUENTE:
                        mt5.shutdown()
            except Exception:
                pass
            if intento < 4:
                time.sleep(2)
        return False


def _quit():
    """NO-OP: la conexión se mantiene viva entre requests."""
    pass   # ← antes cerraba aquí, causando el error -6 en el siguiente request


def _mt5_reset_forzado():
    """Llamar si una operación crítica falla para forzar reconexión."""
    global _mt5_conectado
    _mt5_conectado = False
    # En el puente NO cerramos la terminal (la comparte el bot).
    if not _EN_PUENTE:
        try: mt5.shutdown()
        except Exception: pass


# ══════════════════════════════════════════════════════════════
#  WATCHDOG DEL TÚNEL CLOUDFLARE
#  - Revisa cada 45s si la URL del túnel cambió
#  - Si cambió: actualiza publicar-bot/index.html y redespliega
# ══════════════════════════════════════════════════════════════
_ultima_url_desplegada = [None]   # lista para mutabilidad en closure

def _leer_url_tunel():
    """Lee la URL actual del túnel desde el log de cloudflared."""
    try:
        with open(CF_LOG, encoding="utf-8", errors="ignore") as f:
            contenido = f.read()
        matches = re.findall(r'https://[a-z0-9-]+\.trycloudflare\.com', contenido)
        return matches[-1] if matches else None
    except Exception:
        return None


def _desplegar_url(url):
    """Actualiza el HTML con la nueva URL y redespliega a Cloudflare Pages."""
    try:
        with open(HTML_BOT, encoding="utf-8") as f:
            c = f.read()
        nuevo = re.sub(
            r'var TUNNEL_URL = "https://[^"]*"',
            f'var TUNNEL_URL = "{url}"',
            c
        )
        if nuevo == c:
            return  # ya estaba actualizada
        with open(HTML_BOT, "w", encoding="utf-8") as f:
            f.write(nuevo)
        # Guardar en tunnel_url.txt también
        with open(TUNNEL_FILE, "w") as f:
            f.write(url)
        print(f"[Watchdog] Nueva URL: {url} — desplegando...")
        result = subprocess.run(
            ["npx", "wrangler", "pages", "deploy", "publicar-bot",
             "--project-name=bot-trader-gpt"],
            cwd=BASE, capture_output=True, timeout=90, text=True
        )
        if "Deployment complete" in result.stdout or "Success" in result.stdout:
            print(f"[Watchdog] ✅ Redesplegado OK")
        else:
            print(f"[Watchdog] ⚠️  Deploy output: {result.stdout[-200:]}")
    except Exception as e:
        print(f"[Watchdog] Error: {e}")


def _watchdog_loop():
    """Hilo daemon que vigila la URL del túnel cada 45 segundos."""
    time.sleep(10)   # esperar que el servidor arranque
    while True:
        url = _leer_url_tunel()
        if url and url != _ultima_url_desplegada[0]:
            _ultima_url_desplegada[0] = url
            _desplegar_url(url)
        time.sleep(45)


# Arrancar watchdog SOLO en la laptop (en el VPS no hay tunel de Cloudflare)
if not _EN_PUENTE:
    threading.Thread(target=_watchdog_loop, daemon=True, name="WatchdogTunel").start()


# ══════════════════════════════════════════════════════════════
#  API HANDLERS
# ══════════════════════════════════════════════════════════════
def api_estado():
    data = {
        "conectado": False, "cuenta": "—", "broker": "—",
        "balance": 0, "equity": 0, "profit": 0, "drawdown_pct": 0,
        "bot_activo": True,
        "auto_ejecutar": getattr(config, "AUTO_EJECUTAR", False),
        "score_minimo":  getattr(config, "SCORE_MINIMO", 80),
        "riesgo_usd":    getattr(config, "RIESGO_USD_POR_TRADE", 100),
        "entradas_hoy": 0, "ganadoras_hoy": 0,
        "perdedoras_hoy": 0, "winrate_hoy": 0,
    }
    try:
        with open(PAUSA_FILE) as f:
            data["bot_activo"] = json.load(f).get("activo", True)
    except Exception:
        pass
    if _ini():
        try:
            info = mt5.account_info()
            if info:
                data.update({
                    "conectado": True,
                    "cuenta": str(info.login),
                    "broker": info.server,
                    "balance": round(info.balance, 2),
                    "equity": round(info.equity, 2),
                    "profit": round(info.profit, 2),
                    "drawdown_pct": round((info.equity - info.balance) / info.balance * 100, 2) if info.balance else 0,
                })
        except Exception:
            _mt5_reset_forzado()
    try:
        from tracker import cargar
        hoy = datetime.date.today().isoformat()
        hs = [s for s in cargar() if s.get("fecha", "").startswith(hoy)]
        cerradas = [s for s in hs if s.get("R") is not None]
        wins = [s for s in cerradas if s["R"] > 0]
        data.update({
            "entradas_hoy": len(hs),
            "ganadoras_hoy": len(wins),
            "perdedoras_hoy": len([s for s in cerradas if s["R"] < 0]),
            "winrate_hoy": round(100 * len(wins) / len(cerradas), 1) if cerradas else 0,
        })
    except Exception:
        pass
    return data


def api_posiciones():
    if not _ini(): return []
    try:
        poss = mt5.positions_get() or []
        return [{
            "ticket": p.ticket, "symbol": p.symbol,
            "tipo": "COMPRA" if p.type == 0 else "VENTA",
            "volume": p.volume, "price_open": p.price_open,
            "price_current": p.price_current,
            "sl": p.sl, "tp": p.tp,
            "profit": round(p.profit, 2),
            "magic": p.magic, "comment": p.comment,
        } for p in poss]
    except Exception:
        _mt5_reset_forzado()
        return []


def api_historial():
    if not _ini(): return []
    try:
        desde = datetime.datetime.now() - datetime.timedelta(days=30)
        # +24h en el límite superior: el broker usa UTC+2, Peru es UTC-5
        # sin esto los trades más recientes quedan fuera del rango
        hasta = datetime.datetime.now() + datetime.timedelta(hours=24)
        deals = mt5.history_deals_get(desde, hasta) or []
        result = []
        for d in deals:
            if d.type in (0, 1) and d.entry == 1:
                result.append({
                    "ticket": d.ticket, "symbol": d.symbol,
                    "tipo": "COMPRA" if d.type == 0 else "VENTA",
                    "volume": d.volume, "price": d.price,
                    "profit": round(d.profit, 2),
                    "comment": d.comment, "time": d.time,
                    "time_str": datetime.datetime.fromtimestamp(d.time).strftime("%d/%m %H:%M"),
                })
        return sorted(result, key=lambda x: x["time"], reverse=True)[:60]
    except Exception:
        _mt5_reset_forzado()
        return []


def api_senales():
    try:
        from tracker import cargar
        return cargar()
    except Exception:
        return []


def api_ejecutar(body):
    if not _ini(): return {"ok": False, "error": "MT5 no disponible"}
    try:
        symbol  = body.get("symbol", "GOLD")
        direcc  = body.get("direction", "compra")
        volume  = float(body.get("volume", 0.01))
        sl_val  = float(body.get("sl", 0))
        tp_val  = float(body.get("tp", 0))
        comment = body.get("comment", "Manual UI")
        mt5.symbol_select(symbol, True)
        tick = mt5.symbol_info_tick(symbol)
        info = mt5.symbol_info(symbol)
        if not tick or not info:
            return {"ok": False, "error": f"{symbol} no disponible"}
        filling = mt5.ORDER_FILLING_RETURN if info.filling_mode & 4 else \
                  mt5.ORDER_FILLING_IOC   if info.filling_mode & 2 else mt5.ORDER_FILLING_FOK
        tipo   = mt5.ORDER_TYPE_BUY if direcc == "compra" else mt5.ORDER_TYPE_SELL
        precio = tick.ask if direcc == "compra" else tick.bid
        req = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol,
            "volume": volume, "type": tipo,
            "price": round(precio, info.digits),
            "sl": round(sl_val, info.digits) if sl_val else 0.0,
            "tp": round(tp_val, info.digits) if tp_val else 0.0,
            "deviation": 30, "magic": 234567, "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": filling,
        }
        res = mt5.order_send(req)
        if res and res.retcode == mt5.TRADE_RETCODE_DONE:
            return {"ok": True, "ticket": res.order, "price": round(precio, info.digits)}
        return {"ok": False, "error": f"retcode={res.retcode if res else 'None'}"}
    except Exception as e:
        _mt5_reset_forzado()
        return {"ok": False, "error": str(e)}


def api_cerrar(ticket):
    if not _ini(): return {"ok": False, "error": "MT5 no disponible"}
    try:
        pos = mt5.positions_get(ticket=int(ticket))
        if not pos: return {"ok": False, "error": "Posicion no encontrada"}
        p = pos[0]
        mt5.symbol_select(p.symbol, True)
        tick = mt5.symbol_info_tick(p.symbol)
        info = mt5.symbol_info(p.symbol)
        if not tick or not info: return {"ok": False, "error": "Sin tick"}
        filling = mt5.ORDER_FILLING_RETURN if info.filling_mode & 4 else mt5.ORDER_FILLING_IOC
        tipo_c  = mt5.ORDER_TYPE_SELL if p.type == 0 else mt5.ORDER_TYPE_BUY
        precio  = tick.bid if p.type == 0 else tick.ask
        res = mt5.order_send({
            "action": mt5.TRADE_ACTION_DEAL, "symbol": p.symbol,
            "volume": p.volume, "type": tipo_c, "position": int(ticket),
            "price": round(precio, info.digits), "deviation": 30,
            "magic": p.magic, "comment": "Cierre UI",
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": filling,
        })
        if res and res.retcode == mt5.TRADE_RETCODE_DONE:
            return {"ok": True}
        return {"ok": False, "error": f"retcode={res.retcode if res else 'None'}"}
    except Exception as e:
        _mt5_reset_forzado()
        return {"ok": False, "error": str(e)}


def api_cerrar_todas():
    if not _ini(): return {"ok": False, "cerradas": 0, "fallidas": 0}
    try:
        poss = [p.ticket for p in (mt5.positions_get() or [])]
    except Exception:
        _mt5_reset_forzado()
        return {"ok": False, "cerradas": 0, "fallidas": 0}
    cerradas = fallidas = 0
    for t in poss:
        r = api_cerrar(t)
        if r and r.get("ok"):
            cerradas += 1
        else:
            fallidas += 1
    return {"ok": True, "cerradas": cerradas, "fallidas": fallidas}


def api_pausa(activo):
    with open(PAUSA_FILE, "w") as f:
        json.dump({"activo": activo}, f)
    return {"ok": True, "activo": activo}


def api_config_get():
    return {
        "auto_ejecutar": getattr(config, "AUTO_EJECUTAR", False),
        "score_minimo":  getattr(config, "SCORE_MINIMO", 80),
        "riesgo_usd":    getattr(config, "RIESGO_USD_POR_TRADE", 100),
        "enable_shorts": getattr(config, "ENABLE_SHORTS", True),
    }


def api_config_post(body):
    mapping = {
        "auto_ejecutar": "AUTO_EJECUTAR",
        "score_minimo":  "SCORE_MINIMO",
        "riesgo_usd":    "RIESGO_USD_POR_TRADE",
        "enable_shorts": "ENABLE_SHORTS",
    }
    for key, attr in mapping.items():
        if key in body:
            setattr(config, attr, body[key])
    return {"ok": True}


# ══════════════════════════════════════════════════════════════
#  HTTP HANDLER
# ══════════════════════════════════════════════════════════════
MIME = {".html":"text/html",".js":"application/javascript",
        ".css":"text/css",".json":"application/json",
        ".png":"image/png",".ico":"image/x-icon"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _auth_ok(self):
        """True si no hay proteccion (laptop) o si usuario/clave coinciden (VPS)."""
        if not DIARIO_USER and not DIARIO_PASS:
            return True
        hdr = self.headers.get("Authorization", "")
        if hdr.startswith("Basic "):
            try:
                u, _, p = base64.b64decode(hdr[6:]).decode("utf-8").partition(":")
                if u == DIARIO_USER and p == DIARIO_PASS:
                    return True
            except Exception:
                pass
        return False

    def _pide_login(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Bot Diario"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        ext  = os.path.splitext(path)[1].lower()
        mime = MIME.get(ext, "application/octet-stream")
        try:
            with open(path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", len(data))
            self._cors()
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_response(404); self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200); self._cors(); self.end_headers()

    def _html_page(self, html, code=200):
        body = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._auth_ok(): return self._pide_login()
        p = self.path.split("?")[0]
        if p == "/api/estado":     return self._json(api_estado())
        if p == "/api/posiciones": return self._json(api_posiciones())
        if p == "/api/historial":  return self._json(api_historial())
        if p == "/api/senales":    return self._json(api_senales())
        if p == "/api/config":     return self._json(api_config_get())

        # /set-tunnel → configura el celular y redirige a la app
        if p == "/set-tunnel":
            host   = self.headers.get("Host", "")
            tunnel = f"https://{host}" if host and "trycloudflare" in host else ""
            import urllib.parse
            dest = ("https://bot-trader-gpt.pages.dev/?tunnel=" +
                    urllib.parse.quote(tunnel, safe="")) if tunnel else "https://bot-trader-gpt.pages.dev"
            return self._html_page(
                f'<!DOCTYPE html><html><head><meta charset="UTF-8">'
                f'<meta http-equiv="refresh" content="0;url={dest}"></head>'
                f'<body style="background:#07070f;color:#e8eaf6;font-family:sans-serif;'
                f'display:flex;align-items:center;justify-content:center;height:100vh;margin:0">'
                f'<div style="text-align:center"><div style="font-size:40px">✅</div>'
                f'<p>Configurado. Abriendo bot...</p>'
                f'<a href="{dest}" style="color:#7c4dff">Toca aquí si no redirige</a>'
                f'</div></body></html>')

        # /qr → QR para configurar el celular
        if p == "/qr":
            try:
                with open(TUNNEL_FILE) as f:
                    tunnel = f.read().strip()
            except Exception:
                tunnel = ""
            setup_url = tunnel + "/set-tunnel" if tunnel else ""
            qr_img = (f"https://api.qrserver.com/v1/create-qr-code/"
                      f"?size=300x300&data={setup_url}&bgcolor=0a0a12&color=7c4dff&qzone=2"
                      ) if setup_url else ""
            return self._html_page(
                f'<!DOCTYPE html><html><head><meta charset="UTF-8">'
                f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>Configurar celular</title>'
                f'<style>body{{background:#07070f;color:#e8eaf6;font-family:sans-serif;'
                f'display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}}'
                f'.box{{text-align:center;padding:32px;max-width:400px}}'
                f'h2{{color:#7c4dff;margin-bottom:8px}}p{{color:#888;font-size:14px}}'
                f'.qr{{background:#fff;border-radius:16px;padding:12px;display:inline-block;margin:20px 0}}'
                f'.url{{background:#161628;border:1px solid #2a2a4a;border-radius:8px;'
                f'padding:10px;font-size:12px;color:#7c4dff;word-break:break-all;margin-top:12px}}'
                f'</style></head><body><div class="box">'
                f'<h2>📱 Conectar celular</h2>'
                f'<p>Escanea este QR con la cámara del celular.<br>'
                f'Se configura automáticamente y abre el bot.</p>'
                f'{"<div class=qr><img src=" + chr(39) + qr_img + chr(39) + " width=260 height=260></div>" if qr_img else "<p style=color:#ff6b35>Esperando URL del túnel...</p>"}'
                f'<div class="url">{setup_url or "Inicia el túnel primero (ABRIR DIARIO.bat)"}</div>'
                f'</div></body></html>')

        if p in ("/", "/index.html"): p = "/diario.html"
        self._file(os.path.join(BASE, p.lstrip("/")))

    def do_POST(self):
        if not self._auth_ok(): return self._pide_login()
        p    = self.path.split("?")[0]
        size = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(size)) if size else {}
        if p == "/api/ejecutar":         return self._json(api_ejecutar(body))
        if p == "/api/cerrar_todas":     return self._json(api_cerrar_todas())
        if p == "/api/pausa":            return self._json(api_pausa(body.get("activo", True)))
        if p == "/api/config":           return self._json(api_config_post(body))
        if p.startswith("/api/cerrar/"): return self._json(api_cerrar(p.split("/")[-1]))
        self.send_response(404); self.end_headers()


# ══════════════════════════════════════════════════════════════
#  ARRANQUE
# ══════════════════════════════════════════════════════════════
os.chdir(BASE)
print("=" * 55)
print("  Bot MT5 — Diario de Trading  v4.0")
print(f"  http://localhost:{PORT}/diario.html")
print("  Watchdog de túnel activo (auto-redespliegue)")
print("  Conexión MT5 persistente (sin desconexiones)")
print("  Minimiza esta ventana. NO la cierres.")
print("=" * 55)
try:
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
except OSError:
    print(f"Puerto {PORT} ocupado. Cierra el servidor anterior.")
    sys.exit(1)
except KeyboardInterrupt:
    print("\nServidor cerrado.")
