# ============================================================
#  WALK-FORWARD (anti-overfitting) - Estrategia LONG ONLY XAU/USD
#
#  Metodologia honesta:
#   1) ENTRENAMIENTO (2024): aqui (y SOLO aqui) se optimiza el
#      unico parametro libre = umbral de score.
#   2) El umbral se CONGELA.
#   3) Se evalua ese umbral fijo en VALIDACION y PRUEBA FINAL
#      (datos que el modelo NUNCA uso para ajustar).
#
#  Nota: los PESOS del score son estructurales (no se re-ajustan
#  por segmento); el parametro optimizado walk-forward es el umbral.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from validacion import preparar
from backtest import generar, estadisticas
from backtest_long import score_long

CARPETA = __file__.rsplit("\\", 1)[0]

# Segmentos cronologicos (UTC)
SEGMENTOS = [
    ("ENTRENAMIENTO (2024)",        None,         "2025-01-01"),
    ("VALIDACION (ene-ago 2025)",   "2025-01-01", "2025-09-01"),
    ("PRUEBA FINAL (sep25-may26)",  "2025-09-01", None),
]


def _ts(x):
    return pd.Timestamp(x, tz="UTC") if x else None


def correr(args, desde, hasta, thr):
    trades = generar(*args, score_min=thr, scorer=score_long,
                     desde=_ts(desde), hasta=_ts(hasta))
    return trades, estadisticas(trades)


def main():
    print("Preparando datos reales (GC=F, 1H)...")
    df, args = preparar()

    # ---- 1) OPTIMIZAR umbral SOLO con ENTRENAMIENTO ----
    print("\n[1] Optimizando umbral SOLO con ENTRENAMIENTO (2024)")
    print("    (eligiendo el mejor Profit Factor con >=20 trades)")
    desde_tr, hasta_tr = SEGMENTOS[0][1], SEGMENTOS[0][2]
    mejor_thr, mejor_pf = None, -1.0
    for thr in (80, 82, 84, 86, 88, 90, 92):
        _, s = correr(args, desde_tr, hasta_tr, thr)
        if s.get("n", 0) >= 20:
            print(f"      umbral >{thr}:  n={s['n']:>3}  PF={s['pf']:.2f}  WR={s['winrate']:.1f}%")
            if s["pf"] > mejor_pf:
                mejor_pf, mejor_thr = s["pf"], thr
    print(f"    ==> Umbral CONGELADO (solo train): >{mejor_thr}  (PF train {mejor_pf:.2f})")

    # ---- 2) Evaluar umbral FIJO en los 3 segmentos ----
    print(f"\n[2] Aplicando umbral fijo >{mejor_thr} a los 3 segmentos\n")
    print(f"{'Segmento':<28}{'N':>5}{'WR':>8}{'PF':>7}{'Exp R':>8}{'Neto R':>9}{'DD R':>8}")
    print("-" * 73)
    datos = []
    for nombre, d, h in SEGMENTOS:
        trades, s = correr(args, d, h, mejor_thr)
        datos.append((nombre, trades, s))
        if s.get("n"):
            print(f"{nombre:<28}{s['n']:>5}{s['winrate']:>7.1f}%{s['pf']:>7.2f}"
                  f"{s['expectancy_R']:>+8.3f}{s['neto_R']:>+9.1f}{s['max_dd_R']:>8.1f}")
        else:
            print(f"{nombre:<28}{'sin trades':>40}")

    # ---- 3) Equity curve por segmento ----
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    for ax, (nombre, trades, s) in zip(axes, datos):
        if s.get("n"):
            eq = np.cumsum([t["R"] for t in trades])
            ax.plot(range(1, len(eq) + 1), eq, color="#1f8a4c", linewidth=1.6)
            ax.axhline(0, color="gray", linewidth=.8)
            ax.set_title(f"{nombre}\nPF {s['pf']:.2f} | WR {s['winrate']:.0f}% | "
                         f"DD {s['max_dd_R']:.1f}R | n={s['n']}", fontsize=9)
        ax.set_xlabel("Trade #"); ax.grid(alpha=.3)
    axes[0].set_ylabel("R acumulado")
    fig.suptitle(f"Walk-Forward LONG ONLY  (umbral >{mejor_thr} fijado en entrenamiento)",
                 fontsize=11)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(CARPETA + "\\walkforward_equity.png", dpi=120)
    plt.close(fig)

    # ---- 4) Veredicto de overfitting ----
    s_tr = datos[0][2]
    s_te = datos[2][2]
    print("\n" + "=" * 73)
    print("VEREDICTO DE SOBREAJUSTE (compara ENTRENAMIENTO vs PRUEBA FINAL):")
    if s_te.get("n", 0) >= 15 and s_te["pf"] >= 1.3 and s_te["expectancy_R"] > 0:
        v = "SIN sobreajuste -> el edge se mantiene fuera de muestra."
    elif s_te.get("n", 0) >= 15 and s_te["pf"] >= 1.0 and s_te["expectancy_R"] > 0:
        v = "Sobreajuste LEVE -> rentable fuera de muestra pero mas debil."
    else:
        v = "POSIBLE sobreajuste -> la prueba final se degrada; revisar."
    print(f"  Train PF {s_tr['pf']:.2f}  ->  Test PF {s_te['pf']:.2f}")
    print(f"  {v}")
    print("=" * 73)
    print("\nGrafico guardado: walkforward_equity.png")


if __name__ == "__main__":
    main()
