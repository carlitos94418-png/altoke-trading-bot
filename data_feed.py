# ============================================================
#  Descarga de datos de mercado (yfinance) para el ORO
#  Entrega 1H (base) y 4H (derivado por resampleo)
# ============================================================
import pandas as pd

try:
    import yfinance as yf
except ImportError:
    raise SystemExit(
        "Falta la libreria 'yfinance'. Instalala con:  pip install yfinance"
    )

import config

_AGG = {"Open": "first", "High": "max", "Low": "min",
        "Close": "last", "Volume": "sum"}


def _descargar(intervalo, periodo, ticker=None):
    ticker = ticker or config.ACTIVO
    df = yf.download(
        ticker,
        period=periodo,
        interval=intervalo,
        progress=False,
        auto_adjust=False,
    )
    if df is None or len(df) == 0:
        raise RuntimeError(
            f"No se pudieron descargar datos de '{ticker}'. "
            f"Revisa tu internet o el ticker."
        )
    # yfinance a veces devuelve columnas MultiIndex (Close, GC=F) -> aplanar
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    columnas = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    return df[columnas].dropna()


def resamplear(df, regla="4h"):
    """Convierte velas (ej. 1H) a una temporalidad mayor (ej. 4H)."""
    out = df.resample(regla).agg(_AGG).dropna()
    return out


_aviso_yahoo = False


def obtener_oro(par=None):
    """Devuelve (df_15m, df_1h, df_4h) para un PAR. Fuente: MT5 o Yahoo.

    'par' = dict {"mt5": simbolo, "yahoo": ticker, ...}. Si es None, usa el
    activo unico de config (compatibilidad hacia atras).
    Si config pide MT5 pero no hay puente (Linux/VPS caido), cae a Yahoo.
    """
    global _aviso_yahoo
    simbolo_mt5 = (par or {}).get("mt5") or getattr(config, "SIMBOLO_MT5", "GOLD")
    ticker_yahoo = (par or {}).get("yahoo") or config.ACTIVO

    if str(getattr(config, "FUENTE_DATOS", "yahoo")).lower() == "mt5":
        from mt5_conn import mt5_disponible
        if mt5_disponible():
            from data_feed_mt5 import obtener_oro_mt5
            return obtener_oro_mt5(simbolo_mt5)
        if not _aviso_yahoo:
            print(">> MT5 no disponible en este sistema (Linux/VPS sin puente). "
                  "El bot usara Yahoo Finance.")
            _aviso_yahoo = True
        # continua con Yahoo abajo

    # --- Yahoo (por defecto): 1H base + 4H por resampleo ---
    df_1h = _descargar(config.TF_CONFIRMACION, config.PERIODO_HTF, ticker_yahoo)
    if len(df_1h) < 210:
        raise RuntimeError(
            f"Solo se obtuvieron {len(df_1h)} velas de 1H de {ticker_yahoo}; se "
            f"necesitan ~200 para EMA200. Aumenta PERIODO_HTF en config.py."
        )
    df_4h = resamplear(df_1h, "4h")
    if len(df_4h) < 210:
        raise RuntimeError(
            f"Solo {len(df_4h)} velas de 4H tras resamplear; aumenta PERIODO_HTF."
        )
    # 15M (entrada)
    df_15m = _descargar(config.TF_ENTRADA, config.PERIODO_ENTRADA, ticker_yahoo)
    if len(df_15m) < 60:
        raise RuntimeError(
            f"Solo {len(df_15m)} velas de 15M de {ticker_yahoo}; aumenta PERIODO_ENTRADA."
        )
    return df_15m, df_1h, df_4h
