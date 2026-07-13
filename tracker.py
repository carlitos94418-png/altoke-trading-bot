# ============================================================
#  TRACKER DE SEÑALES — BOT TRADER GPT
#  Registra cada señal enviada y monitorea si toco TP/SL.
#  Guarda historial en senales_historial.json
# ============================================================
import json
import os
from datetime import datetime, timezone

from mt5_conn import get_mt5, mt5_disponible, reset_mt5

import config

HISTORIAL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "senales_historial.json")

R_MAP = {"tp2": 1.5, "tp1be": 0.5, "sl": -1.0, "be": 0.0}


# ---- CARGA / GUARDA ----
def cargar():
    try:
        with open(HISTORIAL, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def guardar(data):
    with open(HISTORIAL, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ---- REGISTRAR SEÑAL ----
def registrar_senal(senal):
    """Guarda la señal en el historial cuando se envia."""
    data = cargar()
    riesgo = getattr(config, "RIESGO_USD_POR_TRADE", 100)
    simbolo = senal.get("simbolo", getattr(config, "SIMBOLO_MT5", "GOLD"))
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    data.append({
        "id": f"{ts}_{simbolo}",              # id unico por par (evita choques)
        "fecha": datetime.now(timezone.utc).isoformat(),
        "simbolo": simbolo,
        "etiqueta": senal.get("etiqueta", "XAU/USD"),
        "direccion": senal["direccion"],
        "entrada": senal["entrada"],
        "sl": senal["sl"],
        "tp1": senal["tp1"],
        "tp2": senal["tp2"],
        "score": senal["score"],
        "confianza": senal["confianza"],
        "razon": senal.get("razon", ""),
        "resultado": "pendiente",
        "R": None,
        "usd": None,
        "riesgo_usd": riesgo,
        "fecha_cierre": None,
        "motivo_cierre": None,
    })
    guardar(data)
    print(f"[Tracker] Señal registrada: {senal.get('etiqueta','')} "
          f"{senal['direccion'].upper()} E={senal['entrada']} score={senal['score']}")


# ---- ACTUALIZAR RESULTADO ----
def actualizar_resultado(id_senal, resultado, precio_cierre=None):
    """Marca una señal como cerrada (tp2/tp1be/sl/be)."""
    data = cargar()
    for s in data:
        if s["id"] == id_senal and s["resultado"] == "pendiente":
            s["resultado"] = resultado
            s["R"] = R_MAP.get(resultado, 0.0)
            s["usd"] = s["R"] * s.get("riesgo_usd", 100)
            s["fecha_cierre"] = datetime.now(timezone.utc).isoformat()
            s["motivo_cierre"] = resultado
            if precio_cierre:
                s["precio_cierre"] = precio_cierre
            guardar(data)
            print(f"[Tracker] Señal {id_senal} cerrada: {resultado} "
                  f"({s['R']:+.1f}R / ${s['usd']:+.0f})")
            return True
    return False


# ---- SIMBOLO MT5 -> ticker Yahoo (para el respaldo) ----
def _yahoo_de(simbolo_mt5):
    for p in getattr(config, "PARES", []):
        if p.get("mt5") == simbolo_mt5:
            return p.get("yahoo") or config.ACTIVO
    return config.ACTIVO


# ---- OBTENER VELAS 15M PARA MONITOREO (por simbolo; MT5 o Yahoo) ----
def _velas_15m_monitoreo(simbolo_mt5, ticker_yahoo=None):
    """Devuelve (df, precio_actual) con columnas 'high'/'low' (minusculas) e
    indice UTC, para UN simbolo. MT5 si esta disponible; si no, Yahoo."""
    import pandas as pd
    ticker_yahoo = ticker_yahoo or _yahoo_de(simbolo_mt5)

    # --- MT5 (dinamico: reconecta si el puente volvio) ---
    if mt5_disponible():
        m = get_mt5()
        if m is not None and m.initialize():
            try:
                rates = m.copy_rates_from_pos(simbolo_mt5, m.TIMEFRAME_M15, 0, 600)
                if rates is not None and len(rates):
                    df = pd.DataFrame(rates)
                    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
                    df = df.set_index("time")
                    tick = m.symbol_info_tick(simbolo_mt5)
                    precio = float(tick.last or tick.bid) if tick else None
                    return df[["high", "low"]], precio
            except Exception:
                reset_mt5()
            finally:
                try: m.shutdown()
                except Exception: pass
        else:
            reset_mt5()

    # --- Yahoo Finance (respaldo) ---
    try:
        from data_feed import _descargar
        df = _descargar(config.TF_ENTRADA, config.PERIODO_ENTRADA, ticker_yahoo)
        if df is None or len(df) == 0:
            return None, None
        df = df.rename(columns={"High": "high", "Low": "low", "Close": "close"})
        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC")
        else:
            df.index = df.index.tz_convert("UTC")
        precio = float(df["close"].iloc[-1]) if "close" in df.columns else None
        return df[["high", "low"]], precio
    except Exception as e:
        print(f"[Tracker] No se pudieron obtener velas de {simbolo_mt5}: {e}")
        return None, None


# ---- MONITOREAR SEÑALES PENDIENTES ----
def monitorear_pendientes():
    """Revisa señales pendientes contra el historial de velas 15M (MT5 o Yahoo).
    Detecta toques de TP/SL aunque el precio ya haya rebotado desde entonces.
    """
    data = cargar()
    pendientes = [s for s in data if s["resultado"] == "pendiente"]
    if not pendientes:
        return

    # Agrupar por simbolo -> pedir las velas de cada par UNA sola vez
    from collections import defaultdict
    por_sim = defaultdict(list)
    for s in pendientes:
        sim = s.get("simbolo") or getattr(config, "SIMBOLO_MT5", "GOLD")
        por_sim[sim].append(s)

    for sim, lista in por_sim.items():
        df, precio_actual = _velas_15m_monitoreo(sim)
        if df is None:
            continue
        _revisar_lista(lista, df, precio_actual)


def _revisar_lista(pendientes, df, precio_actual):
    for s in pendientes:
        dir_  = s["direccion"]
        sl    = s["sl"]
        tp1   = s["tp1"]
        tp2   = s["tp2"]

        # Velas desde que se envio la senal
        try:
            fecha_senal = datetime.fromisoformat(s["fecha"])
        except Exception:
            continue
        sub = df[df.index > fecha_senal]

        # Expirar si lleva mas de EXPIRACION_HORAS
        horas = (datetime.now(timezone.utc) - fecha_senal).total_seconds() / 3600
        if horas >= getattr(config, "EXPIRACION_HORAS", 48):
            actualizar_resultado(s["id"], "be", precio_actual)
            continue

        if len(sub) == 0:
            continue

        if dir_ == "compra":
            toco_tp2 = (sub["high"] >= tp2).any()
            toco_tp1 = (sub["high"] >= tp1).any()
            toco_sl  = (sub["low"]  <= sl).any()
            if toco_tp2:
                actualizar_resultado(s["id"], "tp2", tp2)
            elif toco_sl and not s.get("_tp1_tocado"):
                actualizar_resultado(s["id"], "sl", sl)
            elif toco_sl and s.get("_tp1_tocado"):
                actualizar_resultado(s["id"], "be", sl)
            elif toco_tp1 and not s.get("_tp1_tocado"):
                _marcar_tp1(s["id"])
        else:  # venta
            toco_tp2 = (sub["low"]  <= tp2).any()
            toco_tp1 = (sub["low"]  <= tp1).any()
            toco_sl  = (sub["high"] >= sl).any()
            if toco_tp2:
                actualizar_resultado(s["id"], "tp2", tp2)
            elif toco_sl and not s.get("_tp1_tocado"):
                actualizar_resultado(s["id"], "sl", sl)
            elif toco_sl and s.get("_tp1_tocado"):
                actualizar_resultado(s["id"], "be", sl)
            elif toco_tp1 and not s.get("_tp1_tocado"):
                _marcar_tp1(s["id"])


def _marcar_tp1(id_senal):
    """Marca internamente que TP1 fue tocado (stop a breakeven)."""
    data = cargar()
    for s in data:
        if s["id"] == id_senal:
            s["_tp1_tocado"] = True
            guardar(data)
            print(f"[Tracker] TP1 tocado en señal {id_senal} — stop a breakeven")
            break


# ---- ESTADISTICAS ----
def calcular_stats(senales, riesgo_usd=100):
    """Calcula estadísticas de una lista de señales."""
    cerradas = [s for s in senales if s["resultado"] != "pendiente" and s["R"] is not None]
    if not cerradas:
        return None

    import numpy as np
    Rs = [s["R"] for s in cerradas]
    wins = [r for r in Rs if r > 0]
    losses = [r for r in Rs if r < 0]

    eq = []
    acum = 0
    for r in Rs:
        acum += r
        eq.append(acum)

    pico = []
    max_e = float("-inf")
    for e in eq:
        if e > max_e:
            max_e = e
        pico.append(max_e)

    dd = [e - p for e, p in zip(eq, pico)]
    max_dd = min(dd) if dd else 0

    pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) != 0 else None

    # Por rango de score
    por_score = {}
    for rango in [(80, 85), (86, 90), (91, 95), (96, 100)]:
        grupo = [s for s in cerradas if rango[0] <= s.get("score", 0) <= rango[1]]
        if grupo:
            gr = [s["R"] for s in grupo]
            wr = 100 * len([r for r in gr if r > 0]) / len(gr)
            por_score[f"{rango[0]}-{rango[1]}"] = {
                "n": len(grupo), "wr": wr, "neto": sum(gr)
            }

    return {
        "n_total": len(senales),
        "n_cerradas": len(cerradas),
        "n_pendientes": len(senales) - len(cerradas),
        "ganadoras": len(wins),
        "perdedoras": len(losses),
        "winrate": 100 * len(wins) / len(cerradas) if cerradas else 0,
        "pf": pf,
        "neto_R": sum(Rs),
        "neto_usd": sum(Rs) * riesgo_usd,
        "max_dd_R": max_dd,
        "max_dd_usd": max_dd * riesgo_usd,
        "expectativa": sum(Rs) / len(Rs) if Rs else 0,
        "por_score": por_score,
        "longs": len([s for s in cerradas if s["direccion"] == "compra"]),
        "shorts": len([s for s in cerradas if s["direccion"] == "venta"]),
    }
