# ============================================================
#  Lista los simbolos de oro con su PRECIO actual y su historial,
#  para identificar cual es el ORO real (~4400-4500) y si tiene
#  suficientes velas para EMA200.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import MetaTrader5 as mt5

if not mt5.initialize():
    raise SystemExit(f"No conecta a MT5: {mt5.last_error()}")

acc = mt5.account_info()
print(f"Cuenta: {getattr(acc,'login','?')} ({getattr(acc,'server','?')})\n")

candidatos = ["XAUUSD", "GOLD", "XAUEUR", "XAUAUD", "XAUG",
              "XAUCHF", "XAUGBP", "XAUUSDm", "GOLDm"]

print(f"{'Simbolo':<10}{'Precio':>12}{'velas H1':>10}{'velas H4':>10}")
print("-" * 42)
for sym in candidatos:
    if not mt5.symbol_select(sym, True):
        continue
    r15 = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M15, 0, 1)
    if r15 is None or len(r15) == 0:
        continue
    precio = float(r15[-1]["close"])
    h1 = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_H1, 0, 2000)
    h4 = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_H4, 0, 2000)
    n1 = len(h1) if h1 is not None else 0
    n4 = len(h4) if h4 is not None else 0
    marca = "  <-- ORO REAL" if 3000 < precio < 6000 else ""
    print(f"{sym:<10}{precio:>12.2f}{n1:>10}{n4:>10}{marca}")

mt5.shutdown()
