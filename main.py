# ============================================================
#  BOT TRADER GPT  -  Senales de XAU/USD (ORO)
#  Bot de SENALES (no ejecuta operaciones).
#
#  Uso:
#     python main.py            -> analiza UNA vez y avisa si hay senal
#     python main.py --loop     -> vigila el mercado cada X minutos
#     python main.py --test     -> envia un aviso de prueba
#     python main.py --chatid   -> detecta tu chat_id de Telegram
# ============================================================
import sys
import os
import json
import time
import math
import argparse
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

# Evita que los emojis revienten en la consola de Windows
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import config
from data_feed import obtener_oro
from indicators import calcular_atr, analizar_tendencia, analizar_volumen
from market_structure import (analizar_estructura, soportes_resistencias,
                              detectar_barrido)
from news import analizar_noticias
from scoring import calcular_score
from signal_builder import construir_senal, formatear_mensaje
from whatsapp_green import enviar_whatsapp as enviar_whatsapp_green
from telegram_bot import enviar_telegram, detectar_chat_id
from tracker import registrar_senal, monitorear_pendientes, cargar as cargar_historial
from executor import abrir_orden, vigilar_tp1

ESTADO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "estado.json")

# ¿Hay MT5 disponible? (nativo en Windows, o puente mt5linux en el VPS)
# Define si se puede auto-ejecutar. En Windows con MT5 nativo, igual que antes.
from mt5_conn import mt5_disponible
_MT5_DISPONIBLE = mt5_disponible()


def _auto_ejecutar_activo():
    """True solo si el usuario lo pidio Y MT5 existe en este sistema."""
    return bool(getattr(config, "AUTO_EJECUTAR", False)) and _MT5_DISPONIBLE


# ------------------- PANEL WEB (fusionado) -------------------
def capturar_snapshot():
    """Lee cuenta/posiciones/historial del MT5 y los guarda para el panel web.
    Corre SIEMPRE en el hilo del bot (misma conexion, sin concurrencia)."""
    if not _MT5_DISPONIBLE:
        return
    try:
        import panel_estado
        from mt5_conn import get_mt5, reset_mt5
    except Exception:
        return
    m = get_mt5()
    if m is None:
        return
    try:
        if not m.initialize():
            reset_mt5()          # puente caido -> reconectar la proxima
            return
        snap = {"ts": time.time(), "conectado": False}
        info = m.account_info()
        if info:
            bal = float(info.balance)
            snap.update({
                "conectado": True, "cuenta": str(info.login), "broker": info.server,
                "balance": round(bal, 2), "equity": round(float(info.equity), 2),
                "profit": round(float(info.profit), 2),
                "drawdown_pct": round((info.equity - bal) / bal * 100, 2) if bal else 0,
            })
        # Posiciones abiertas
        try:
            poss = m.positions_get() or []
            snap["posiciones"] = [{
                "ticket": p.ticket, "symbol": p.symbol,
                "tipo": "COMPRA" if p.type == 0 else "VENTA",
                "volume": p.volume, "price_open": p.price_open,
                "price_current": p.price_current, "sl": p.sl, "tp": p.tp,
                "profit": round(p.profit, 2), "magic": p.magic, "comment": p.comment,
            } for p in poss]
        except Exception:
            pass
        # Historial (ultimos 30 dias)
        try:
            desde = datetime.now() - timedelta(days=30)
            hasta = datetime.now() + timedelta(hours=24)
            deals = m.history_deals_get(desde, hasta) or []
            hist = []
            for d in deals:
                if d.type in (0, 1) and d.entry == 1:
                    hist.append({
                        "ticket": d.ticket, "symbol": d.symbol,
                        "tipo": "COMPRA" if d.type == 0 else "VENTA",
                        "volume": d.volume, "price": d.price,
                        "profit": round(d.profit, 2), "comment": d.comment,
                        "time": d.time,
                        "time_str": datetime.fromtimestamp(d.time).strftime("%d/%m %H:%M"),
                    })
            snap["historial"] = sorted(hist, key=lambda x: x["time"], reverse=True)[:60]
        except Exception:
            pass
        panel_estado.set_snapshot(snap)
    except Exception as e:
        print(f"[Snapshot] {e}")
        reset_mt5()              # ante fallo -> reconectar la proxima
    finally:
        try:
            m.shutdown()
        except Exception:
            pass


def _quiza_iniciar_panel():
    """Arranca el panel web en un hilo si PANEL_PORT esta definido (VPS)."""
    port = os.environ.get("PANEL_PORT")
    if not port:
        return
    try:
        import threading
        import panel_server
        threading.Thread(target=panel_server.iniciar_panel, args=(int(port),),
                         daemon=True, name="Panel").start()
        print(f">> Panel web activo en el puerto {port}")
    except Exception as e:
        print(f">> No se pudo iniciar el panel: {e}")


def _dormir_actualizando(espera):
    """Duerme 'espera' segundos pero refresca el snapshot cada ~60s."""
    fin = time.time() + espera
    while time.time() < fin:
        time.sleep(min(60, max(1, fin - time.time())))
        capturar_snapshot()


def _enviar_aviso(mensaje):
    """Manda el aviso por el canal elegido en config.py."""
    canal = str(getattr(config, "CANAL_AVISO", "telegram")).lower()
    if canal == "ambos":
        ok1 = enviar_whatsapp_green(mensaje)
        ok2 = enviar_telegram(mensaje)
        return ok1 or ok2
    if canal == "whatsapp":
        return enviar_whatsapp_green(mensaje)
    return enviar_telegram(mensaje)


def _ahora_ny():
    return datetime.now(ZoneInfo(getattr(config, "ZONA_HORARIA", "America/New_York")))


def _en_horario(ahora_ny):
    """True si estamos dentro de la sesion operativa (08:00-12:00 NY)."""
    if not getattr(config, "FILTRO_HORARIO", False):
        return True
    return config.HORARIO_INICIO <= ahora_ny.hour < config.HORARIO_FIN


# ------------------- Estado / anti-spam -------------------
def _cargar_estado():
    try:
        with open(ESTADO, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _guardar_estado(d):
    try:
        with open(ESTADO, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def _pares():
    """Lista de pares a operar. Si no hay PARES, usa el activo unico (compat)."""
    p = getattr(config, "PARES", None)
    if p:
        return p
    return [{"mt5": getattr(config, "SIMBOLO_MT5", "GOLD"), "yahoo": config.ACTIVO,
             "nombre": getattr(config, "NOMBRE_ACTIVO", "ORO"),
             "etiqueta": "XAU/USD", "digits": 2}]


def _en_cooldown(simbolo):
    """Regla 1: tras enviar una senal EN ESE SIMBOLO, bloquear COOLDOWN_HORAS."""
    est = _cargar_estado()
    ult = (est.get(simbolo) or {}).get("ultima_senal")
    if not ult:
        return False
    try:
        ts = datetime.fromisoformat(ult["ts"])
    except Exception:
        return False
    horas = (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0
    return horas < config.COOLDOWN_HORAS


def _estado_operacion(df_15m, simbolo):
    """Regla 2: estado de la ultima operacion DE ESE SIMBOLO."""
    est = _cargar_estado()
    ult = (est.get(simbolo) or {}).get("ultima_senal")
    if not ult or "entry" not in ult:
        return "ninguna"
    try:
        ts = datetime.fromisoformat(ult["ts"])
    except Exception:
        return "ninguna"
    horas = (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0
    if horas >= getattr(config, "EXPIRACION_HORAS", 48):
        return "expirada"
    try:
        sub = df_15m[df_15m.index > ts]
    except Exception:
        sub = df_15m
    if len(sub):
        if ult.get("direccion") == "venta":          # SHORT: baja=TP1, sube=SL
            if (sub["Low"] <= ult["tp1"]).any():
                return "tp1"
            if (sub["High"] >= ult["sl"]).any():
                return "sl"
        else:                                          # LONG: sube=TP1, baja=SL
            if (sub["High"] >= ult["tp1"]).any():
                return "tp1"
            if (sub["Low"] <= ult["sl"]).any():
                return "sl"
    return "activa"


def _marcar_enviada(senal):
    est = _cargar_estado()
    simbolo = senal.get("simbolo", getattr(config, "SIMBOLO_MT5", "GOLD"))
    est.setdefault(simbolo, {})["ultima_senal"] = {
        "direccion": senal["direccion"],
        "ts": datetime.now(timezone.utc).isoformat(),
        "entry": senal["entrada"],
        "sl": senal["sl"],
        "tp1": senal["tp1"],
    }
    _guardar_estado(est)


# ------------------- Analisis -------------------
def analizar(par=None):
    """Corre todo el pipeline (4H/1H/15M) para UN par y devuelve una senal o None."""
    par = par or _pares()[0]
    simbolo = par.get("mt5", getattr(config, "SIMBOLO_MT5", "GOLD"))
    dig = int(par.get("digits", 2))

    df_15m, df_1h, df_4h = obtener_oro(par)
    precio = float(df_15m["Close"].iloc[-1])
    atr = float(calcular_atr(df_15m).iloc[-1])           # ATR de 15M (entrada)

    t4h = analizar_tendencia(df_4h)                      # tendencia principal
    t1h = analizar_tendencia(df_1h)                      # confirmacion
    estructura = analizar_estructura(df_15m)             # estructura en 15M
    volumen = analizar_volumen(df_15m)                   # volumen en 15M
    barrido = detectar_barrido(df_15m)                   # liquidez en 15M
    sr = soportes_resistencias(df_1h, precio=precio)     # zonas fuertes 1H
    noticias = analizar_noticias()

    resultado = calcular_score(t1h, t4h, estructura, volumen,
                               barrido, noticias, sr, atr)

    ahora_ny = _ahora_ny()
    dentro = _en_horario(ahora_ny)

    _imprimir_resumen(precio, t4h, t1h, estructura, volumen, barrido,
                      noticias, sr, resultado, ahora_ny, dentro, par)

    # ---- VETO: no operar durante noticias de alto impacto ----
    if noticias["riesgo"] == "alto":
        print(">> VETO por noticias de alto impacto USD. No se genera senal.\n")
        return None

    if resultado["direccion"] == "ninguna":
        return None
    if resultado["score"] <= config.SCORE_MINIMO:
        return None

    # ---- FILTRO HORARIO: solo enviar en la sesion 08:00-12:00 NY ----
    if not dentro:
        print(">> Fuera de horario operativo (08:00-12:00 NY). "
              "El bot analiza pero NO envia senal.\n")
        return None

    # ---- FILTRO DE FRECUENCIA (por par) ----
    op = _estado_operacion(df_15m, simbolo)
    if op == "activa":
        print(f">> {simbolo}: operacion activa, nueva senal ignorada.\n")
        return None
    if _en_cooldown(simbolo):
        print(f">> {simbolo}: senal bloqueada por cooldown ({config.COOLDOWN_HORAS}h).\n")
        return None

    return construir_senal(resultado, t4h, t1h, estructura, volumen,
                           barrido, noticias, sr, atr, precio, par)


def _imprimir_resumen(precio, t4h, t1h, estructura, volumen, barrido,
                      noticias, sr, resultado, ahora_ny=None, dentro=True, par=None):
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    d = resultado["desglose"]
    par = par or {}
    nombre = par.get("nombre", getattr(config, "NOMBRE_ACTIVO", "ORO"))
    dig = int(par.get("digits", 2))
    print("\n" + "=" * 54)
    modo = "LONG + SHORT" if getattr(config, "ENABLE_SHORTS", False) else "LONG ONLY"
    print(f" {nombre}   |   {ahora}   |   {modo}")
    print("=" * 54)
    if ahora_ny is not None and getattr(config, "FILTRO_HORARIO", False):
        estado = "DENTRO" if dentro else "FUERA de horario operativo"
        print(f" Horario NY   : {ahora_ny.strftime('%H:%M')}  ({estado} 08:00-12:00)")
    print(f" Precio (15M) : {precio:.{dig}f}")
    print(f" Tendencia 4H : {t4h['direccion']} {t4h['fuerza']}")
    print(f" Confirm. 1H  : {t1h['direccion']} {t1h['fuerza']}")
    print(f" Estruct. 15M : {estructura['evento']} ({estructura['sesgo']})")
    print(f" Volumen 15M  : {volumen['estado']}")
    print(f" Liquidez 15M : {barrido['detalle']}")
    print(f" Noticias     : {noticias['detalle']}")
    print("-" * 54)
    print(f" Tendencia (4H+1H) ... {d['tendencia']}/30")
    print(f" Estructura (15M) .... {d['estructura']}/35")
    print(f" Soportes/Resist ..... {d['sr']}/20")
    print(f" Volumen (15M) ....... {d['volumen']}/5")
    print(f" Liquidez (15M) ...... {d['liquidez']}/5")
    print(f" Noticias ............ {d['noticias']}/5")
    print("-" * 54)
    print(f" DIRECCION: {resultado['direccion'].upper()}   "
          f"SCORE FINAL: {resultado['score']}/100   "
          f"(minimo para avisar: >{config.SCORE_MINIMO})")
    print("=" * 54)


# ------------------- Ejecuciones -------------------
def ejecutar_una_vez(par=None):
    try:
        senal = analizar(par)
    except Exception as e:
        etiq = (par or {}).get("mt5", "")
        print(f"[ERROR] {etiq} {e}")
        return

    if not senal:
        print(">> Sin senal de alta probabilidad por ahora.\n")
        return

    ahora_ny = _ahora_ny()
    mensaje = formatear_mensaje(senal, hora_ny=ahora_ny.strftime("%H:%M"),
                                fecha=ahora_ny.strftime("%Y-%m-%d"))
    print("\n" + mensaje + "\n")

    if _enviar_aviso(mensaje):
        _marcar_enviada(senal)
        registrar_senal(senal)      # ← guarda en historial para tracking
        if _auto_ejecutar_activo():
            abrir_orden(senal)      # ← abre la orden en MT5 automaticamente


def _segundos_hasta_proxima_vela():
    """Calcula cuántos segundos faltan para el próximo cierre de vela de 15M.
    Los cierres ocurren en :00, :15, :30 y :45 de cada hora (UTC).
    Se añaden 5 segundos de buffer para que la vela ya esté disponible en MT5.
    """
    ahora = datetime.now(timezone.utc)
    seg_en_hora = ahora.minute * 60 + ahora.second
    # Siguiente marca de 900 s (15 min) desde el inicio de la hora
    sig_marca = math.ceil((seg_en_hora + 1) / 900) * 900
    return max((sig_marca - seg_en_hora) + 5, 10)  # mínimo 10 s


def bucle():
    pares = _pares()
    nombres = ", ".join(p.get("etiqueta", p.get("mt5", "?")) for p in pares)
    print(f"BOT TRADER GPT en marcha (MULTI-PAR: {nombres}). "
          "Sincronizado con cierres de vela de 15M (:00 :15 :30 :45). "
          "(Ctrl+C para salir)")
    _quiza_iniciar_panel()          # ← arranca el panel web (si PANEL_PORT esta puesto)
    capturar_snapshot()             # ← snapshot inicial para el panel
    while True:
        monitorear_pendientes()     # ← revisa si senales abiertas tocaron TP/SL (todos los pares)
        if _auto_ejecutar_activo():
            pendientes = [s for s in cargar_historial() if s["resultado"] == "pendiente"]
            vigilar_tp1(pendientes) # ← mueve SL a BE cuando toca TP1 (por par)
        for par in pares:           # ← analiza y opera CADA par
            ejecutar_una_vez(par)
        capturar_snapshot()         # ← actualiza el panel tras la ronda
        espera = _segundos_hasta_proxima_vela()
        print(f">> Proxima revision en {espera // 60}m {espera % 60}s "
              f"(proximo cierre de vela 15M)\n")
        try:
            _dormir_actualizando(espera)   # duerme, refrescando el panel cada 60s
        except KeyboardInterrupt:
            print("\nDetenido por el usuario. Hasta luego!")
            break


def prueba_aviso():
    canal = str(getattr(config, "CANAL_AVISO", "telegram")).lower()
    ok = _enviar_aviso(f"✅ Prueba BOT TRADER GPT: {canal.upper()} conectado. Las senales de ORO llegaran aqui.")
    print("Resultado de la prueba:", "OK" if ok else "FALLO")


def mostrar_chatid():
    cid = detectar_chat_id()
    if cid:
        print(f"\n>> Tu chat_id es: {cid}")
        print(f'>> Pegalo en config.py:  TELEGRAM_CHAT_ID = "{cid}"\n')
    else:
        print("\n>> No se encontro tu chat_id.")
        print("   1) Revisa que TELEGRAM_TOKEN este puesto en config.py.")
        print("   2) Escribele un mensaje a tu bot en Telegram y reintenta.\n")


# ------------------- Main -------------------
def main():
    parser = argparse.ArgumentParser(description="BOT TRADER GPT - senales XAU/USD")
    parser.add_argument("--loop", action="store_true",
                        help="Vigila el mercado en bucle")
    parser.add_argument("--test", action="store_true",
                        help="Envia un aviso de prueba y sale")
    parser.add_argument("--chatid", action="store_true",
                        help="Detecta y muestra tu chat_id de Telegram")
    parser.add_argument("--reporte", action="store_true",
                        help="Genera y envia el reporte semanal")
    parser.add_argument("--cerrar", action="store_true",
                        help="Cerrar señal pendiente manualmente")
    args = parser.parse_args()

    if args.chatid:
        mostrar_chatid()
    elif args.test:
        prueba_aviso()
    elif args.reporte:
        import reporte as rp
        todas = rp.cargar() if hasattr(rp, "cargar") else []
        from tracker import cargar as tc
        todas = tc()
        senales = rp._filtrar_por_periodo(todas, 7)
        texto = rp.generar_reporte(senales, "REPORTE SEMANAL")
        print("\n" + texto)
        resp = input("\n¿Enviar por WhatsApp? (s/n): ").strip().lower()
        if resp == "s":
            ok = _enviar_aviso(texto)
            print("Enviado:", "OK" if ok else "FALLO")
    elif args.cerrar:
        import reporte as rp
        rp.cerrar_manualmente()
    elif args.loop:
        bucle()
    else:
        for par in _pares():
            ejecutar_una_vez(par)


if __name__ == "__main__":
    main()
