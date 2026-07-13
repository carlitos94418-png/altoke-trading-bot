# ============================================================
#  VALIDACION OUT-OF-SAMPLE (walk-forward) de la v2 optimizada
#  Entrena/ajusta en la 1a mitad, valida en la 2a mitad (no vista).
#  Tambien desglosa por anio (regimenes distintos del oro).
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pandas as pd
from backtest import (cargar, ema, atr, precalcular_swings, score_v2,
                      generar, estadisticas, AGG)


def preparar():
    df = cargar()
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
    return df, (df, e50_1, e200_1, e50_4, e200_4, c4, atr_v, volma, sh, sl_sw)


def linea(nombre, s):
    if not s.get("n"):
        print(f"  {nombre:<32} sin trades")
        return
    print(f"  {nombre:<32} n={s['n']:>4} | WR {s['winrate']:>5.1f}% | "
          f"PF {s['pf']:>5.2f} | exp {s['expectancy_R']:+.3f}R | "
          f"neto {s['neto_R']:>+6.1f}R | DD {s['max_dd_R']:>6.1f}R")


def main():
    print("Preparando datos reales...")
    df, args = preparar()
    print(f"  {len(df)} velas | {df.index.min().date()} -> {df.index.max().date()}")

    mid = pd.Timestamp("2025-03-20", tz="UTC")
    print(f"\nCorte In-Sample / Out-of-Sample: {mid.date()}")

    resultados_oos = {}
    for thr in (85, 90):
        print(f"\n=== v2 OPTIMIZADA, umbral > {thr} ===")
        s_is = estadisticas(generar(*args, score_min=thr, scorer=score_v2, hasta=mid))
        s_oos = estadisticas(generar(*args, score_min=thr, scorer=score_v2, desde=mid))
        linea("IN-SAMPLE  (2024-01 .. 2025-03)", s_is)
        linea("OUT-SAMPLE (2025-03 .. 2026-06)", s_oos)
        resultados_oos[thr] = s_oos

    print("\n=== DESGLOSE POR ANIO (umbral > 90) ===")
    for y in (2024, 2025, 2026):
        d0 = pd.Timestamp(f"{y}-01-01", tz="UTC")
        d1 = pd.Timestamp(f"{y + 1}-01-01", tz="UTC")
        s = estadisticas(generar(*args, score_min=90, scorer=score_v2, desde=d0, hasta=d1))
        linea(f"Anio {y}", s)

    # Veredicto basado en el OUT-OF-SAMPLE a umbral 90
    print("\n" + "=" * 60)
    oos = resultados_oos[90]
    if oos.get("n", 0) >= 20 and oos["pf"] >= 1.2 and oos["expectancy_R"] > 0 and oos["winrate"] >= 50:
        veredicto = "PASA  ->  el edge se mantiene en datos NO vistos."
    elif oos.get("n", 0) >= 20 and oos["pf"] >= 1.0 and oos["expectancy_R"] > 0:
        veredicto = "PASA PARCIAL -> rentable fuera de muestra pero mas debil."
    else:
        veredicto = "NO PASA -> posible sobre-ajuste; revisar antes de produccion."
    print("VEREDICTO OUT-OF-SAMPLE (umbral 90):", veredicto)
    print("=" * 60)


if __name__ == "__main__":
    main()
