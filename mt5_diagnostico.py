# ============================================================
#  DIAGNOSTICO de conexion a MetaTrader 5
#  - Verifica que MT5 este abierto y conectado.
#  - Lista los simbolos de ORO disponibles (GOLD / XAU).
#  - Prueba descargar velas del simbolo configurado.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

try:
    import MetaTrader5 as mt5
except ImportError:
    raise SystemExit("Falta la libreria MetaTrader5 (pip install MetaTrader5).")

import pandas as pd

print("Conectando a MetaTrader 5...")
if not mt5.initialize():
    print("ERROR: no se pudo conectar a MT5.")
    print("  -> Abre MetaTrader 5, inicia sesion en tu cuenta y reintenta.")
    print("  -> Detalle:", mt5.last_error())
    raise SystemExit

info = mt5.terminal_info()
acc = mt5.account_info()
print(f"Conectado OK. Terminal: {getattr(info,'name','?')} | "
      f"Cuenta: {getattr(acc,'login','?')} ({getattr(acc,'server','?')})")

print("\nBuscando simbolos de ORO (GOLD / XAU)...")
todos = mt5.symbols_get()
oro = [s.name for s in todos if "GOLD" in s.name.upper() or "XAU" in s.name.upper()]
if oro:
    print("  Simbolos encontrados:", ", ".join(oro))
else:
    print("  No se encontraron simbolos con GOLD/XAU. Revisa tu Market Watch.")

# Probar el simbolo mas probable
candidatos = ["GOLD"] + [s for s in oro if s != "GOLD"]
print("\nProbando descargar velas...")
for sym in candidatos:
    if not mt5.symbol_select(sym, True):
        continue
    rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M15, 0, 5)
    if rates is not None and len(rates):
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        print(f"  [OK] '{sym}' -> {len(rates)} velas. Ultimo cierre: {df['close'].iloc[-1]}")
        print(f"        Usa este nombre en config.py:  SIMBOLO_MT5 = \"{sym}\"")
        break
    else:
        print(f"  [--] '{sym}' no devolvio datos.")

mt5.shutdown()
print("\nDiagnostico terminado.")
