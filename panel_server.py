# ============================================================
#  PANEL WEB (fusionado en el bot)  —  BOT TRADER GPT
#  Sirve diario.html + la API leyendo el SNAPSHOT que captura
#  el bot (panel_estado) y el historial de senales (tracker).
#  NO abre conexion propia al MT5  ->  no choca con el bot.
#  Protegido con Basic Auth (DIARIO_USER / DIARIO_PASS).
# ============================================================
import os, json, base64, datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import config
import panel_estado

try:
    from tracker import cargar as _tracker_cargar
except Exception:
    def _tracker_cargar():
        return []

BASE = os.path.dirname(os.path.abspath(__file__))
PAUSA_FILE  = os.path.join(BASE, "estado_bot_ui.json")
DIARIO_USER = os.environ.get("DIARIO_USER", "")
DIARIO_PASS = os.environ.get("DIARIO_PASS", "")

MIME = {".html": "text/html", ".js": "application/javascript",
        ".css": "text/css", ".json": "application/json",
        ".png": "image/png", ".ico": "image/x-icon"}


# ---------------- API (todo lee del snapshot / tracker) ----------------
def _stats_hoy():
    try:
        hoy = datetime.date.today().isoformat()
        hs = [s for s in _tracker_cargar() if str(s.get("fecha", "")).startswith(hoy)]
        cerradas = [s for s in hs if s.get("R") is not None]
        wins = [s for s in cerradas if s["R"] > 0]
        return {
            "entradas_hoy": len(hs),
            "ganadoras_hoy": len(wins),
            "perdedoras_hoy": len([s for s in cerradas if s["R"] < 0]),
            "winrate_hoy": round(100 * len(wins) / len(cerradas), 1) if cerradas else 0,
        }
    except Exception:
        return {"entradas_hoy": 0, "ganadoras_hoy": 0, "perdedoras_hoy": 0, "winrate_hoy": 0}


def api_estado():
    snap = panel_estado.get_snapshot()
    data = {
        "conectado": snap.get("conectado", False),
        "cuenta": snap.get("cuenta", "—"), "broker": snap.get("broker", "—"),
        "balance": snap.get("balance", 0), "equity": snap.get("equity", 0),
        "profit": snap.get("profit", 0), "drawdown_pct": snap.get("drawdown_pct", 0),
        "bot_activo": True,
        "auto_ejecutar": getattr(config, "AUTO_EJECUTAR", False),
        "score_minimo":  getattr(config, "SCORE_MINIMO", 80),
        "riesgo_usd":    getattr(config, "RIESGO_USD_POR_TRADE", 100),
    }
    try:
        with open(PAUSA_FILE) as f:
            data["bot_activo"] = json.load(f).get("activo", True)
    except Exception:
        pass
    data.update(_stats_hoy())
    return data


def api_posiciones():
    return panel_estado.get_snapshot().get("posiciones", [])


def api_historial():
    return panel_estado.get_snapshot().get("historial", [])


def api_senales():
    try:
        return _tracker_cargar()
    except Exception:
        return []


def api_config_get():
    return {
        "auto_ejecutar": getattr(config, "AUTO_EJECUTAR", False),
        "score_minimo":  getattr(config, "SCORE_MINIMO", 80),
        "riesgo_usd":    getattr(config, "RIESGO_USD_POR_TRADE", 100),
        "enable_shorts": getattr(config, "ENABLE_SHORTS", True),
    }


def api_config_post(body):
    mapping = {"auto_ejecutar": "AUTO_EJECUTAR", "score_minimo": "SCORE_MINIMO",
               "riesgo_usd": "RIESGO_USD_POR_TRADE", "enable_shorts": "ENABLE_SHORTS"}
    for k, a in mapping.items():
        if k in body:
            setattr(config, a, body[k])
    return {"ok": True}


def api_pausa(activo):
    with open(PAUSA_FILE, "w") as f:
        json.dump({"activo": activo}, f)
    return {"ok": True, "activo": activo}


# ---------------- HTTP ----------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _auth_ok(self):
        if not DIARIO_USER and not DIARIO_PASS:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                u, _, p = base64.b64decode(h[6:]).decode("utf-8").partition(":")
                if u == DIARIO_USER and p == DIARIO_PASS:
                    return True
            except Exception:
                pass
        return False

    def _pide_login(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Bot Panel"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json(self, data, code=200):
        b = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(b))
        self._cors()
        self.end_headers()
        self.wfile.write(b)

    def _file(self, path):
        ext = os.path.splitext(path)[1].lower()
        mime = MIME.get(ext, "application/octet-stream")
        try:
            with open(path, "rb") as f:
                d = f.read()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", len(d))
            self._cors()
            self.end_headers()
            self.wfile.write(d)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if not self._auth_ok():
            return self._pide_login()
        p = self.path.split("?")[0]
        if p == "/api/estado":     return self._json(api_estado())
        if p == "/api/posiciones": return self._json(api_posiciones())
        if p == "/api/historial":  return self._json(api_historial())
        if p == "/api/senales":    return self._json(api_senales())
        if p == "/api/config":     return self._json(api_config_get())
        if p in ("/", "/index.html"):
            p = "/diario.html"
        self._file(os.path.join(BASE, p.lstrip("/")))

    def do_POST(self):
        if not self._auth_ok():
            return self._pide_login()
        p = self.path.split("?")[0]
        size = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(size)) if size else {}
        if p == "/api/pausa":  return self._json(api_pausa(body.get("activo", True)))
        if p == "/api/config": return self._json(api_config_post(body))
        # Operar manual (abrir/cerrar) NO se hace desde el panel: usar el MT5 (VNC)
        if p in ("/api/ejecutar", "/api/cerrar_todas") or p.startswith("/api/cerrar/"):
            return self._json({"ok": False, "error": "Para operar manual usa el MetaTrader (VNC)."})
        self.send_response(404)
        self.end_headers()


def iniciar_panel(port=8082):
    """Arranca el servidor del panel (bloqueante; llamar en un hilo)."""
    os.chdir(BASE)
    print(f"[Panel] Sirviendo win-rate + trades en 0.0.0.0:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
