# ============================================================
#  BACKTEST FINAL DE VALIDACION  -  Estrategia OPCION C
#  LONG ONLY + 24 horas + score>90 (todos los filtros, cooldown 4h).
#  Compara contra la version ORIGINAL (LONG + horario 08-12) para
#  confirmar: + frecuencia, calidad mantenida, drawdown bajo.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from validacion import preparar
from backtest import generar, estadisticas
from backtest_long import score_long

CARPETA = __file__.rsplit("\\", 1)[0]
THR = 90
COOLDOWN = 4


def main():
    print("Preparando datos reales (GC=F, 1H, ~2.4 anios)...")
    df, args = preparar()
    meses = (df.index.max() - df.index.min()).days / 30.44

    # ORIGINAL: long only + horario 08-12 NY
    orig = generar(*args, score_min=THR, scorer=score_long,
                   hora_ini=8, hora_fin=12, cooldown_bars=COOLDOWN)
    # OPCION C: long only + 24 horas
    C = generar(*args, score_min=THR, scorer=score_long, cooldown_bars=COOLDOWN)

    sO, sC = estadisticas(orig), estadisticas(C)

    print("\n" + "#" * 60)
    print("  VALIDACION FINAL - OPCION C (LONG ONLY + 24h)")
    print("#" * 60)
    print(f"Periodo: {df.index.min().date()} -> {df.index.max().date()}  "
          f"({meses:.1f} meses)\n")
    print(f"{'Metrica':<26}{'ORIGINAL (long+horario)':>26}{'OPCION C (long+24h)':>22}")
    print("-" * 74)

    def fila(nom, k, fmt):
        a = format(sO[k], fmt) if sO.get("n") else "-"
        b = format(sC[k], fmt) if sC.get("n") else "-"
        print(f"{nom:<26}{a:>26}{b:>22}")

    fila("Numero de senales", "n", "d")
    print(f"{'Operaciones por mes':<26}{sO['n']/meses:>26.1f}{sC['n']/meses:>22.1f}")
    fila("Winrate %", "winrate", ".1f")
    fila("Profit Factor", "pf", ".2f")
    fila("Drawdown maximo R", "max_dd_R", ".1f")
    fila("Ganancia neta R", "neto_R", "+.1f")
    fila("Ganancia neta USD", "neto_usd", "+.0f")
    fila("Expectativa R/trade", "expectancy_R", "+.3f")
    print("-" * 74)

    # Equity de la OPCION C
    plt.figure(figsize=(10, 4.2))
    plt.plot(np.cumsum([t["R"] for t in C]), color="#1f8a4c", linewidth=1.8)
    plt.axhline(0, color="gray", linewidth=.7)
    plt.title(f"OPCION C (LONG ONLY + 24h) - Equity R | PF {sC['pf']:.2f} "
              f"WR {sC['winrate']:.0f}% DD {sC['max_dd_R']:.1f}R")
    plt.xlabel("Trade #"); plt.ylabel("R acumulado"); plt.grid(alpha=.3)
    plt.tight_layout(); plt.savefig(CARPETA + "\\final_equity.png", dpi=120); plt.close()

    # Confirmacion de objetivos
    print("\n=== CONFIRMACION DE OBJETIVOS ===")
    mas_freq = sC['n'] > sO['n']
    dd_bajo = abs(sC['max_dd_R']) <= 6
    calidad = sC['pf'] >= 1.5 and sC['winrate'] >= 55
    print(f"[{'OK' if mas_freq else 'NO'}] Mas frecuencia que el original: "
          f"{sO['n']/meses:.1f} -> {sC['n']/meses:.1f} ops/mes")
    print(f"[{'OK' if calidad else 'NO'}] Calidad mantenida: PF {sC['pf']:.2f}, WR {sC['winrate']:.1f}%")
    print(f"[{'OK' if dd_bajo else 'NO'}] Drawdown bajo: {sC['max_dd_R']:.1f}R")
    print("\nGrafico: final_equity.png")
    print("#" * 60)


if __name__ == "__main__":
    main()
