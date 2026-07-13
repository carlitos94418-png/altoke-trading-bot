# ============================================================
#  Indicadores: EMA, ATR, Tendencia y Volumen
# ============================================================
import pandas as pd
import config


def ema(serie, periodo):
    return serie.ewm(span=periodo, adjust=False).mean()


def calcular_atr(df, periodo=None):
    """Average True Range -> mide la volatilidad (para SL/TP)."""
    periodo = periodo or config.ATR_PERIODO
    high, low, close = df["High"], df["Low"], df["Close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(span=periodo, adjust=False).mean()


def analizar_tendencia(df):
    """Tendencia con EMA50 y EMA200."""
    ema50 = ema(df["Close"], 50)
    ema200 = ema(df["Close"], 200)
    precio = float(df["Close"].iloc[-1])
    e50 = float(ema50.iloc[-1])
    e200 = float(ema200.iloc[-1])

    if e50 > e200 and precio > e50:
        direccion, fuerza = "alcista", "fuerte"
    elif e50 > e200:
        direccion, fuerza = "alcista", "moderada"
    elif e50 < e200 and precio < e50:
        direccion, fuerza = "bajista", "fuerte"
    elif e50 < e200:
        direccion, fuerza = "bajista", "moderada"
    else:
        direccion, fuerza = "lateral", "debil"

    return {
        "direccion": direccion,
        "fuerza": fuerza,
        "ema50": e50,
        "ema200": e200,
        "precio": precio,
    }


def analizar_volumen(df, ventana=20):
    """Compara el volumen actual contra su promedio reciente."""
    vol = df["Volume"]
    if vol.fillna(0).sum() == 0:
        return {"disponible": False, "ratio": 0.0, "estado": "sin datos"}

    vol_actual = float(vol.iloc[-1])
    vol_medio = float(vol.iloc[-ventana:].mean())
    ratio = (vol_actual / vol_medio) if vol_medio > 0 else 0.0

    if ratio >= 1.5:
        estado = "muy alto"
    elif ratio >= 1.0:
        estado = "alto"
    elif ratio >= 0.6:
        estado = "normal"
    else:
        estado = "bajo"

    return {"disponible": True, "ratio": ratio, "estado": estado}
