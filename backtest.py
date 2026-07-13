# ============================================================
#  BACKTESTING  -  Estrategia XAU/USD (ORO)
#  Compara v1 (ORIGINAL) vs v2 (OPTIMIZADA) sobre datos reales.
#  Datos: yfinance GC=F, ~2.4 anios de velas 1H. Sin lookahead.
#
#  v1 usa el scoring del bot en vivo (scoring.calcular_score).
#  v2 aplica las mejoras del backtest:
#    - Liquidez corregida (premia entrada calmada) y con menos peso.
#    - Volumen con menos peso (casi no discriminaba).
#    - Estructura y S/R con MAS peso (son los que aportan).
#    - Umbral subido a 85.
#
#  NOTA HONESTA: ejecucion en 1H (no hay 2 anios de 15M gratis).
#  Filtro de noticias = aproximacion (NFP primer viernes + FOMC).
# ============================================================
import sys
import numpy as np
import pandas as pd

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import yfinance as yf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import config
from scoring import calcular_score

CARPETA = __file__.rsplit("\\", 1)[0]
DER = 3
IZQ = 3
START = 250
MAX_HOLD = 48
AGG = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}

FOMC = {
    "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31",
    "2024-09-18", "2024-11-07", "2024-12-18",
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30",
    "2025-09-17", "2025-10-29", "2025-12-10",
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29",
    "2026-09-16", "2026-10-28", "2026-12-09",
}


# ---------------- 1. DATOS + INDICADORES ----------------
def cargar():
    df = yf.download("GC=F", period="730d", interval="1h",
                     progress=False, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def atr(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    pc = c.shift(1)
    tr = pd.concat([(h - l), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(span=n, adjust=False).mean()


def precalcular_swings(df):
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)
    sh, sl = [], []
    for i in range(IZQ, n - DER):
        vh = highs[i - IZQ:i + DER + 1]
        vl = lows[i - IZQ:i + DER + 1]
        if highs[i] == vh.max() and vh.argmax() == IZQ:
            sh.append((i, float(highs[i]), i + DER))
        if lows[i] == vl.min() and vl.argmin() == IZQ:
            sl.append((i, float(lows[i]), i + DER))
    return sh, sl


# ---------------- 2. CONSTRUCTORES ----------------
def trend_dict(precio, e50, e200):
    if np.isnan(e50) or np.isnan(e200) or np.isnan(precio):
        return {"direccion": "lateral", "fuerza": "debil",
                "ema50": 0.0, "ema200": 0.0, "precio": 0.0}
    if e50 > e200 and precio > e50:
        d, f = "alcista", "fuerte"
    elif e50 > e200:
        d, f = "alcista", "moderada"
    elif e50 < e200 and precio < e50:
        d, f = "bajista", "fuerte"
    elif e50 < e200:
        d, f = "bajista", "moderada"
    else:
        d, f = "lateral", "debil"
    return {"direccion": d, "fuerza": f, "ema50": e50, "ema200": e200, "precio": precio}


def estructura_dict(conf_high, conf_low, cierre):
    res = {"evento": "ninguno", "sesgo": "neutral",
           "tendencia_estructural": "lateral", "ultimo_high": None, "ultimo_low": None}
    if len(conf_high) < 2 or len(conf_low) < 2:
        return res
    uh, uh_prev = conf_high[-1], conf_high[-2]
    ul, ul_prev = conf_low[-1], conf_low[-2]
    hh, hl = uh > uh_prev, ul > ul_prev
    lh, ll = uh < uh_prev, ul < ul_prev
    tend = "alcista" if (hh and hl) else ("bajista" if (lh and ll) else "lateral")
    res["tendencia_estructural"] = tend
    res["ultimo_high"], res["ultimo_low"] = uh, ul
    if cierre > uh:
        res["evento"], res["sesgo"] = ("CHOCH", "alcista") if tend == "bajista" else ("BOS", "alcista")
    elif cierre < ul:
        res["evento"], res["sesgo"] = ("CHOCH", "bajista") if tend == "alcista" else ("BOS", "bajista")
    else:
        res["evento"], res["sesgo"] = "ninguno", tend
    return res


def barrido_dict(conf_high, conf_low, hi, lo, cierre):
    res = {"barrido": False, "tipo": None, "sesgo": "neutral"}
    if not conf_high or not conf_low:
        return res
    nh, nl = conf_high[-1], conf_low[-1]
    if hi > nh and cierre < nh:
        res.update(barrido=True, tipo="alta", sesgo="bajista")
    elif lo < nl and cierre > nl:
        res.update(barrido=True, tipo="baja", sesgo="alcista")
    return res


def sr_dict(conf_high, conf_low, precio):
    sup = [p for p in conf_low[-150:] if p < precio]
    res = [p for p in conf_high[-150:] if p > precio]
    return {
        "precio": precio,
        "soporte_cercano": max(sup) if sup else None,
        "resistencia_cercana": min(res) if res else None,
        "soportes": sorted(set(sup), reverse=True)[:3],
        "resistencias": sorted(set(res))[:3],
    }


def es_noticia_alto_impacto(ts):
    u = ts.tz_convert("UTC")
    if u.weekday() == 4 and u.day <= 7 and 12 <= u.hour < 15:
        return True
    if u.strftime("%Y-%m-%d") in FOMC and 18 <= u.hour <= 20:
        return True
    return False


# ---------------- SCORING v2 (OPTIMIZADO) ----------------
# Pesos: Tendencia 30 | Estructura 35 | S/R 20 | Volumen 5 | Liquidez 5 | Noticias 5
def score_v2(t1h, t4h, est, vol, bar, noticias, sr, atr_val):
    if t4h["direccion"] in ("alcista", "bajista"):
        sesgo = t4h["direccion"]
    elif t1h["direccion"] in ("alcista", "bajista"):
        sesgo = t1h["direccion"]
    elif est["sesgo"] in ("alcista", "bajista"):
        sesgo = est["sesgo"]
    elif bar["sesgo"] in ("alcista", "bajista"):
        sesgo = bar["sesgo"]
    else:
        sesgo = None
    if sesgo is None:
        return {"direccion": "ninguna", "sesgo": "neutral", "score": 0,
                "desglose": {"tendencia": 0, "estructura": 0, "volumen": 0,
                             "liquidez": 0, "noticias": 0, "sr": 0}}
    direccion = "compra" if sesgo == "alcista" else "venta"

    # Tendencia (30)
    d1, d4 = t1h["direccion"], t4h["direccion"]
    f1, f4 = t1h["fuerza"], t4h["fuerza"]
    if d4 == sesgo and d1 == sesgo:
        p_t = 30 if (f4 == "fuerte" and f1 == "fuerte") else 25
    elif d4 == sesgo and d1 == "lateral":
        p_t = 19
    elif d4 == "lateral" and d1 == sesgo:
        p_t = 14
    elif d4 == sesgo and d1 != sesgo:
        p_t = 12
    else:
        p_t = 7

    # Estructura (35)
    align = est["sesgo"] == sesgo
    ev = est["evento"]
    if ev == "BOS" and align:
        p_e = 35
    elif ev == "CHOCH" and align:
        p_e = 26
    elif ev == "ninguno" and align:
        p_e = 18
    elif not align and est["sesgo"] in ("alcista", "bajista"):
        p_e = 6
    else:
        p_e = 12

    # S/R (20) - premia fuerte entrar cerca de un nivel
    precio = sr["precio"]
    sop, resi = sr["soporte_cercano"], sr["resistencia_cercana"]
    if atr_val <= 0:
        p_sr = 10
    else:
        if direccion == "compra":
            cerca = sop is not None and (precio - sop) <= 1.0 * atr_val
            espacio = (resi - precio) if resi is not None else 99 * atr_val
        else:
            cerca = resi is not None and (resi - precio) <= 1.0 * atr_val
            espacio = (precio - sop) if sop is not None else 99 * atr_val
        p_sr = 14 if cerca else 8
        if espacio >= 2.0 * atr_val:
            p_sr += 6
        elif espacio < 1.0 * atr_val:
            p_sr -= 6
        p_sr = max(0, min(20, p_sr))

    # Volumen (5)
    p_v = {"muy alto": 5, "alto": 4, "normal": 3, "bajo": 1, "sin datos": 3}.get(vol["estado"], 3)

    # Liquidez (5) - CORREGIDA: calma = bueno; barrido en la vela de entrada = malo
    if bar["sesgo"] == sesgo:
        p_l = 1                       # barrido a favor en la vela (entrada ruidosa)
    elif bar["sesgo"] in ("alcista", "bajista"):
        p_l = 0                       # barrido en contra
    else:
        p_l = 5                       # sin barrido (entrada calmada)

    # Noticias (5)
    p_n = {"bajo": 5, "alto": 0, "desconocido": 3}.get(noticias["riesgo"], 3)

    score = max(0, min(100, int(round(p_t + p_e + p_sr + p_v + p_l + p_n))))
    return {"direccion": direccion, "sesgo": sesgo, "score": score,
            "desglose": {"tendencia": int(p_t), "estructura": int(p_e), "volumen": int(p_v),
                         "liquidez": int(p_l), "noticias": int(p_n), "sr": int(round(p_sr))}}


# ---------------- 3. SIMULAR + GENERAR ----------------
def simular(df, i_entry, direction, entry, sl, tp1, tp2):
    risk = abs(entry - sl)
    if risk <= 0:
        return 0.0, i_entry, "invalido"
    half = False
    realized = 0.0
    cur_sl = sl
    end = min(len(df), i_entry + 1 + MAX_HOLD)
    H, L, C = df["High"].values, df["Low"].values, df["Close"].values
    for k in range(i_entry + 1, end):
        hi, lo = H[k], L[k]
        if direction == "compra":
            if lo <= cur_sl:
                realized += (0.5 if half else 1.0) * ((cur_sl - entry) / risk)
                return realized, k, ("be" if half else "sl")
            if not half and hi >= tp1:
                realized += 0.5 * ((tp1 - entry) / risk)
                half, cur_sl = True, entry
            if half and hi >= tp2:
                realized += 0.5 * ((tp2 - entry) / risk)
                return realized, k, "tp2"
        else:
            if hi >= cur_sl:
                realized += (0.5 if half else 1.0) * ((entry - cur_sl) / risk)
                return realized, k, ("be" if half else "sl")
            if not half and lo <= tp1:
                realized += 0.5 * ((entry - tp1) / risk)
                half, cur_sl = True, entry
            if half and lo <= tp2:
                realized += 0.5 * ((entry - tp2) / risk)
                return realized, k, "tp2"
    last = C[end - 1]
    rl = (last - entry) / risk if direction == "compra" else (entry - last) / risk
    realized += (0.5 if half else 1.0) * rl
    return realized, end - 1, "timeout"


def generar(df, e50_1, e200_1, e50_4, e200_4, c4, atr_v, volma, sh, sl_sw,
            news_on=True, score_min=80, scorer=calcular_score,
            desde=None, hasta=None, hora_ini=None, hora_fin=None,
            cooldown_bars=0):
    C, H, L = df["Close"].values, df["High"].values, df["Low"].values
    V = df["Volume"].values
    idx = df.index
    conf_high, conf_low = [], []
    ish, isl = 0, 0
    ocupado_hasta = -1
    trades = []

    for i in range(START, len(df)):
        while ish < len(sh) and sh[ish][2] <= i:
            conf_high.append(sh[ish][1]); ish += 1
        while isl < len(sl_sw) and sl_sw[isl][2] <= i:
            conf_low.append(sl_sw[isl][1]); isl += 1
        if i <= ocupado_hasta:
            continue
        ts = idx[i]
        if (desde is not None and ts < desde) or (hasta is not None and ts >= hasta):
            continue
        if hora_ini is not None:
            h_ny = ts.tz_convert("America/New_York").hour
            if not (hora_ini <= h_ny < hora_fin):
                continue
        if np.isnan(e200_1[i]) or np.isnan(e200_4[i]) or np.isnan(volma[i]) or np.isnan(atr_v[i]):
            continue

        cierre = C[i]
        t1h = trend_dict(cierre, e50_1[i], e200_1[i])
        t4h = trend_dict(c4[i], e50_4[i], e200_4[i])
        est = estructura_dict(conf_high, conf_low, cierre)
        bar = barrido_dict(conf_high, conf_low, H[i], L[i], cierre)
        srd = sr_dict(conf_high, conf_low, cierre)

        ratio = (V[i] / volma[i]) if volma[i] > 0 else 0.0
        if ratio >= 1.5:
            ev = "muy alto"
        elif ratio >= 1.0:
            ev = "alto"
        elif ratio >= 0.6:
            ev = "normal"
        else:
            ev = "bajo"
        vol = {"disponible": True, "ratio": ratio, "estado": ev}

        alto = news_on and es_noticia_alto_impacto(idx[i])
        noticias = {"disponible": True, "riesgo": "alto" if alto else "bajo",
                    "eventos_proximos": [], "detalle": ""}

        r = scorer(t1h, t4h, est, vol, bar, noticias, srd, atr_v[i])
        if alto or r["direccion"] == "ninguna" or r["score"] <= score_min:
            continue

        entry = cierre
        a = atr_v[i]
        if r["direccion"] == "compra":
            sl_p = entry - config.ATR_SL * a
            tp1 = entry + config.ATR_TP1 * a
            tp2 = entry + config.ATR_TP2 * a
        else:
            sl_p = entry + config.ATR_SL * a
            tp1 = entry - config.ATR_TP1 * a
            tp2 = entry - config.ATR_TP2 * a

        R, kexit, motivo = simular(df, i, r["direccion"], entry, sl_p, tp1, tp2)
        # Regla 2 (una posicion a la vez) + Regla 1 (cooldown tras la entrada)
        ocupado_hasta = max(kexit, i + cooldown_bars)
        trades.append({
            "entrada_t": idx[i], "salida_t": idx[kexit],
            "dir": r["direccion"], "score": r["score"], "desglose": r["desglose"],
            "entry": round(entry, 2), "sl": round(sl_p, 2),
            "tp1": round(tp1, 2), "tp2": round(tp2, 2),
            "R": R, "motivo": motivo,
        })
    return trades


# ---------------- 4. ESTADISTICAS ----------------
def _fmt_mes(k):
    return f"{int(k[0])}-{int(k[1]):02d}"


def estadisticas(trades, riesgo_usd=100.0):
    n = len(trades)
    if n == 0:
        return {"n": 0}
    Rs = np.array([t["R"] for t in trades])
    wins, losses = Rs[Rs > 0], Rs[Rs < 0]
    eq = np.cumsum(Rs)
    dd = eq - np.maximum.accumulate(eq)
    serie = pd.Series(Rs, index=pd.to_datetime([t["salida_t"] for t in trades]))
    mensual = serie.groupby([serie.index.year, serie.index.month]).sum()
    pf = (wins.sum() / abs(losses.sum())) if losses.sum() != 0 else float("inf")
    return {
        "n": n,
        "compras": sum(1 for t in trades if t["dir"] == "compra"),
        "ventas": sum(1 for t in trades if t["dir"] == "venta"),
        "ganadoras": int((Rs > 0).sum()), "perdedoras": int((Rs < 0).sum()),
        "winrate": 100.0 * (Rs > 0).mean(), "pf": pf,
        "avg_win": wins.mean() if len(wins) else 0.0,
        "avg_loss": losses.mean() if len(losses) else 0.0,
        "rr": (wins.mean() / abs(losses.mean())) if len(wins) and len(losses) else 0.0,
        "neto_R": Rs.sum(), "neto_usd": Rs.sum() * riesgo_usd,
        "expectancy_R": Rs.mean(),
        "max_dd_R": dd.min(), "max_dd_usd": dd.min() * riesgo_usd,
        "mejor_mes": mensual.max(), "mejor_mes_k": _fmt_mes(mensual.idxmax()),
        "peor_mes": mensual.min(), "peor_mes_k": _fmt_mes(mensual.idxmin()),
        "eq": eq, "dd": dd, "mensual": mensual,
    }


def analisis_filtros(trades, comps=None):
    if comps is None:
        comps = {"tendencia": 25, "estructura": 25, "volumen": 15,
                 "liquidez": 15, "noticias": 10, "sr": 10}
    out = {}
    for c, mx in comps.items():
        thr = 0.6 * mx
        alto = [t for t in trades if t["desglose"][c] >= thr]
        bajo = [t for t in trades if t["desglose"][c] < thr]
        wa = 100.0 * np.mean([t["R"] > 0 for t in alto]) if alto else float("nan")
        wb = 100.0 * np.mean([t["R"] > 0 for t in bajo]) if bajo else float("nan")
        out[c] = {"n_alto": len(alto), "wr_alto": wa, "n_bajo": len(bajo),
                  "wr_bajo": wb, "lift": (wa - wb) if (alto and bajo) else float("nan")}
    return out


# ---------------- 5. GRAFICOS ----------------
def graficos(st, trades, prefijo="bt"):
    plt.figure(figsize=(10, 4))
    plt.plot(st["eq"], color="#1f8a4c")
    plt.title(f"Curva de equity ({prefijo}) - R acumulado")
    plt.xlabel("Trade #"); plt.ylabel("R acumulado"); plt.grid(alpha=.3)
    plt.tight_layout(); plt.savefig(f"{CARPETA}\\{prefijo}_equity.png", dpi=110); plt.close()

    plt.figure(figsize=(10, 3))
    plt.fill_between(range(len(st["dd"])), st["dd"], 0, color="#c0392b", alpha=.5)
    plt.title(f"Drawdown ({prefijo}) - R"); plt.xlabel("Trade #"); plt.ylabel("R"); plt.grid(alpha=.3)
    plt.tight_layout(); plt.savefig(f"{CARPETA}\\{prefijo}_drawdown.png", dpi=110); plt.close()

    m = st["mensual"]
    etiquetas = [f"{y}-{mo:02d}" for (y, mo) in m.index]
    colores = ["#1f8a4c" if v >= 0 else "#c0392b" for v in m.values]
    plt.figure(figsize=(11, 4))
    plt.bar(range(len(m)), m.values, color=colores)
    plt.xticks(range(len(m)), etiquetas, rotation=90, fontsize=7)
    plt.title(f"P&L mensual ({prefijo}) - R"); plt.ylabel("R"); plt.grid(alpha=.3, axis="y")
    plt.tight_layout(); plt.savefig(f"{CARPETA}\\{prefijo}_mensual.png", dpi=110); plt.close()

    sc = np.array([t["score"] for t in trades])
    rr = np.array([t["R"] > 0 for t in trades])
    buckets = [(80, 85), (86, 90), (91, 100)]
    xs, ys, ns = [], [], []
    for a, b in buckets:
        mm = (sc >= a) & (sc <= b)
        if mm.sum():
            xs.append(f"{a}-{b}"); ys.append(100 * rr[mm].mean()); ns.append(int(mm.sum()))
    plt.figure(figsize=(6, 4))
    plt.bar(xs, ys, color="#2c6fbb")
    for i, (yv, nv) in enumerate(zip(ys, ns)):
        plt.text(i, yv + 1, f"{yv:.0f}%\n(n={nv})", ha="center", fontsize=9)
    plt.title(f"Winrate por score ({prefijo})"); plt.ylabel("Winrate %")
    plt.ylim(0, 100); plt.tight_layout()
    plt.savefig(f"{CARPETA}\\{prefijo}_winrate_score.png", dpi=110); plt.close()


# ---------------- 6. MAIN ----------------
def main():
    print("Descargando datos reales de oro (GC=F, 1H, ~2.4 anios)...")
    df = cargar()
    print(f"  {len(df)} velas 1H | {df.index.min()} -> {df.index.max()}")

    e50_1 = ema(df["Close"], 50).values
    e200_1 = ema(df["Close"], 200).values
    atr_v = atr(df).values
    volma = df["Volume"].rolling(20).mean().values

    df4 = df.resample("4h").agg(AGG).dropna()
    fin = df4.index + pd.Timedelta(hours=4)
    hi4 = pd.DataFrame({"e50": ema(df4["Close"], 50).values,
                        "e200": ema(df4["Close"], 200).values,
                        "c": df4["Close"].values}, index=fin).sort_index()
    e50_4 = hi4["e50"].reindex(df.index, method="ffill").values
    e200_4 = hi4["e200"].reindex(df.index, method="ffill").values
    c4 = hi4["c"].reindex(df.index, method="ffill").values

    sh, sl_sw = precalcular_swings(df)
    args = (df, e50_1, e200_1, e50_4, e200_4, c4, atr_v, volma, sh, sl_sw)

    print("Generando v1 (original, score>80) y v2 (optimizada, score>85)...")
    t1 = generar(*args, news_on=True, score_min=80, scorer=calcular_score)
    t2 = generar(*args, news_on=True, score_min=85, scorer=score_v2)
    s1, s2 = estadisticas(t1), estadisticas(t2)

    sweep2 = {}
    for thr in (75, 80, 85, 90):
        sweep2[thr] = estadisticas(generar(*args, news_on=True, score_min=thr, scorer=score_v2))

    comps_v2 = {"tendencia": 30, "estructura": 35, "volumen": 5,
                "liquidez": 5, "noticias": 5, "sr": 20}
    filt2 = analisis_filtros(t2, comps_v2)

    if s2["n"]:
        graficos(s2, t2, "bt2")
    _reporte(df, s1, s2, sweep2, filt2, t2)


def _reporte(df, s1, s2, sweep2, filt2, trades2):
    L = []
    p = L.append
    p("\n" + "#" * 62)
    p("  BACKTEST XAU/USD - v1 ORIGINAL  vs  v2 OPTIMIZADA")
    p("#" * 62)
    p(f"Periodo: {df.index.min().date()} -> {df.index.max().date()} | "
      f"{len(df)} velas 1H | riesgo 100 USD/trade")
    p("")
    p("=== COMPARATIVA ===")
    p(f"{'Metrica':<22}{'v1 (>80)':>14}{'v2 (>85)':>14}")
    def fila(nom, k, fmt):
        a = format(s1[k], fmt) if s1.get('n') else '-'
        b = format(s2[k], fmt) if s2.get('n') else '-'
        p(f"{nom:<22}{a:>14}{b:>14}")
    fila("Senales", "n", "d")
    fila("Winrate %", "winrate", ".1f")
    fila("Profit Factor", "pf", ".2f")
    fila("R:R promedio", "rr", ".2f")
    fila("Expectativa R", "expectancy_R", ".3f")
    fila("Ganancia neta R", "neto_R", ".1f")
    fila("Ganancia neta USD", "neto_usd", ".0f")
    fila("Drawdown max R", "max_dd_R", ".1f")
    p(f"{'Compras/Ventas':<22}{str(s1['compras'])+'/'+str(s1['ventas']):>14}"
      f"{str(s2['compras'])+'/'+str(s2['ventas']):>14}")
    p(f"{'Mejor mes':<22}{s1['mejor_mes_k']:>14}{s2['mejor_mes_k']:>14}")
    p(f"{'Peor mes':<22}{s1['peor_mes_k']:>14}{s2['peor_mes_k']:>14}")
    p("")
    p("=== v2: VALOR DE CADA FILTRO (winrate ALTO vs BAJO) ===")
    p(f"{'Filtro':<12}{'n alto':>8}{'WR alto':>9}{'n bajo':>8}{'WR bajo':>9}{'lift':>7}")
    for c, d in filt2.items():
        wa = f"{d['wr_alto']:.0f}%" if d['n_alto'] else "-"
        wb = f"{d['wr_bajo']:.0f}%" if d['n_bajo'] else "-"
        lf = f"{d['lift']:.0f}%" if d['n_alto'] and d['n_bajo'] else "-"
        p(f"{c:<12}{d['n_alto']:>8}{wa:>9}{d['n_bajo']:>8}{wb:>9}{lf:>7}")
    p("")
    p("=== v2: SENSIBILIDAD AL UMBRAL ===")
    p(f"{'Umbral':>7}{'trades':>8}{'WR':>8}{'PF':>7}{'neto R':>9}{'DD R':>8}")
    for thr, s in sweep2.items():
        if s.get("n"):
            p(f">{thr:>6}{s['n']:>8}{s['winrate']:>7.1f}%{s['pf']:>7.2f}"
              f"{s['neto_R']:>9.1f}{s['max_dd_R']:>8.1f}")
    p("")
    p("=== v2: EJEMPLOS DE SENALES (primeras 8) ===")
    for t in trades2[:8]:
        p(f"{str(t['entrada_t'])[:16]} | {t['dir'].upper():<6} sc {t['score']} | "
          f"E {t['entry']} SL {t['sl']} TP2 {t['tp2']} | {t['motivo']:>7} -> {t['R']:+.2f}R")
    p("#" * 62)
    texto = "\n".join(L)
    print(texto)
    with open(CARPETA + "\\backtest_resultados.txt", "w", encoding="utf-8") as f:
        f.write(texto)
    print("\nGuardado: backtest_resultados.txt + graficos bt2_*.png")


if __name__ == "__main__":
    main()
