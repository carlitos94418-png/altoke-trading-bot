# ============================================================
#  Datos de mercado desde MetaTrader 5 (precios reales del broker)
#  Entrega 15M, 1H y 4H NATIVOS (sin resampleo).
#  Requiere: MetaTrader 5 abierto y con sesion iniciada.
# ============================================================
import pandas as pd

from mt5_conn import get_mt5, reset_mt5

import config


def _rates(mt5, symbol, tf, n):
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, n)
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"MT5 no devolvio datos de '{symbol}'.")
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.set_index("time").rename(columns={
        "open": "Open", "high": "High", "low": "Low",
        "close": "Close", "tick_volume": "Volume"})
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def obtener_oro_mt5(symbol=None):
    """Devuelve (df_15m, df_1h, df_4h) desde MetaTrader 5 para 'symbol'.
    Si no se pasa symbol, usa config.SIMBOLO_MT5 (compatibilidad)."""
    symbol = symbol or getattr(config, "SIMBOLO_MT5", "GOLD")
    mt5 = get_mt5()                    # <- dinamico: si el puente volvio, reconecta
    if mt5 is None:
        raise RuntimeError("Sin conexion a MT5 (puente caido o libreria ausente).")
    try:
        if not mt5.initialize():
            reset_mt5()                # <- fuerza reconexion en el proximo intento
            raise RuntimeError(
                "No se pudo conectar a MetaTrader 5. "
                f"Detalle: {mt5.last_error()}")
        if not mt5.symbol_select(symbol, True):
            raise RuntimeError(
                f"El simbolo '{symbol}' no esta disponible en el broker.")
        df_15m = _rates(mt5, symbol, mt5.TIMEFRAME_M15, 600)
        df_1h = _rates(mt5, symbol, mt5.TIMEFRAME_H1, 1500)
        df_4h = _rates(mt5, symbol, mt5.TIMEFRAME_H4, 1000)
    except Exception:
        reset_mt5()                    # <- ante cualquier fallo, reconectar la proxima
        raise
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass

    if len(df_1h) < 210 or len(df_4h) < 210:
        raise RuntimeError(
            f"Pocos datos historicos en MT5 para EMA200 en {symbol}. "
            "Abre su grafico en H1 y H4 unos segundos y reintenta.")
    return df_15m, df_1h, df_4h
