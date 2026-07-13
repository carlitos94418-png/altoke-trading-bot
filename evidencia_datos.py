# ============================================================
#  EVIDENCIA: datos historicos REALES usados en el backtest.
#  Descarga en vivo desde Yahoo Finance (yfinance) y guarda CSV.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import yfinance as yf
import pandas as pd

TICKER = "GC=F"   # Oro - COMEX Gold Futures (front-month continuo)

print("=" * 60)
print(" PROVEEDOR : Yahoo Finance  (libreria: yfinance)")
print(f" TICKER    : {TICKER}  (Gold Futures COMEX, proxy de XAU/USD)")
print(" LLAMADA   : yf.download('GC=F', period='730d', interval='1h')")
print("=" * 60)

df = yf.download(TICKER, period="730d", interval="1h",
                 progress=False, auto_adjust=False)
if isinstance(df.columns, pd.MultiIndex):
    df.columns = df.columns.get_level_values(0)
df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()

print(f"\nVELAS (filas) ....... {len(df)}")
print(f"COLUMNAS ............ {list(df.columns)}")
print(f"FECHA INICIAL ....... {df.index.min()}")
print(f"FECHA FINAL ......... {df.index.max()}")
print(f"ZONA HORARIA ........ {df.index.tz}")
print(f"VOLUMEN TOTAL ....... {int(df['Volume'].sum()):,}  (>0 = mercado real)")

print("\n----- PRIMERAS 3 VELAS REALES -----")
print(df.head(3).to_string())
print("\n----- ULTIMAS 3 VELAS REALES -----")
print(df.tail(3).to_string())

ruta = __file__.rsplit("\\", 1)[0] + "\\datos_oro_GC=F_1H.csv"
df.to_csv(ruta)
print(f"\nCSV GUARDADO -> {ruta}")
print(f"Tamano aprox. -> {len(df)} filas x 5 columnas")
