# ============================================================
#  BACKTEST COMPARATIVO - Filtro de frecuencia (cooldown 4h)
#  A: estrategia actual (LONG ONLY + horario, 1 posicion a la vez).
#  B: lo mismo + cooldown de 4 horas tras cada entrada.
#  (No se modifica ninguna otra regla.)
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

import config
from validacion import preparar
from backtest import generar, estadisticas
from backtest_long import score_long

CARPETA = __file__.rsplit("\\", 1)[0]
COOLDOWN_BARS = 4   # 4 velas de 1H = 4 horas


def main():
    print("Preparando datos reales (GC=F, 1H, ~2.4 anios)...")
    df, args = preparar()
    thr = config.SCORE_MINIMO
    # Misma estrategia actual (LONG ONLY + horario 08-12). Solo cambia el cooldown.
    base = dict(score_min=thr, scorer=score_long, hora_ini=8, hora_fin=12)

    A = generar(*args, **base, cooldown_bars=0)              # actual
    B = generar(*args, **base, cooldown_bars=COOLDOWN_BARS)  # con cooldown 4h
    sA, sB = estadisticas(A), estadisticas(B)

    print("\n" + "#" * 60)
    print(f"  FILTRO DE FRECUENCIA (cooldown 4h) - LONG ONLY, score>{thr}")
    print("#" * 60)
    print(f"{'Metrica':<24}{'A: actual':>16}{'B: cooldown 4h':>16}")
    print("-" * 56)

    def fila(nom, k, fmt):
        a = format(sA[k], fmt) if sA.get("n") else "-"
        b = format(sB[k], fmt) if sB.get("n") else "-"
        print(f"{nom:<24}{a:>16}{b:>16}")

    fila("Numero de senales", "n", "d")
    fila("Winrate %", "winrate", ".1f")
    fila("Profit Factor", "pf", ".2f")
    fila("Expectativa R/trade", "expectancy_R", "+.3f")
    fila("Drawdown maximo R", "max_dd_R", ".1f")
    fila("Ganancia neta R", "neto_R", "+.1f")
    print("-" * 56)

    # Equity curve comparativa
    plt.figure(figsize=(10, 4.5))
    if sA.get("n"):
        plt.plot(np.cumsum([t["R"] for t in A]), label=f"A: actual (n={sA['n']})",
                 color="#888888", linewidth=1.6)
    if sB.get("n"):
        plt.plot(np.cumsum([t["R"] for t in B]), label=f"B: cooldown 4h (n={sB['n']})",
                 color="#1f8a4c", linewidth=1.8)
    plt.axhline(0, color="gray", linewidth=.7)
    plt.title("Equity curve: con vs sin cooldown de 4h (R acumulado)")
    plt.xlabel("Trade #"); plt.ylabel("R acumulado")
    plt.legend(); plt.grid(alpha=.3); plt.tight_layout()
    plt.savefig(CARPETA + "\\frecuencia_equity.png", dpi=120); plt.close()

    # Veredicto
    print("\n=== VEREDICTO ===")
    if not (sA.get("n") and sB.get("n")):
        print("Datos insuficientes.")
        return
    quitadas = sA["n"] - sB["n"]
    print(f"El cooldown eliminó {quitadas} senales repetidas "
          f"({sA['n']} -> {sB['n']}).")
    if sB["expectancy_R"] >= sA["expectancy_R"] and sB["pf"] >= sA["pf"]:
        concl = ("Mejora la CALIDAD: misma o mayor expectativa y PF con menos "
                 "senales. El cooldown filtra entradas redundantes sin perder edge.")
    elif sB["expectancy_R"] >= sA["expectancy_R"]:
        concl = ("Mejora la expectativa por trade (entradas mas limpias), "
                 "aunque baja la ganancia total por operar menos.")
    else:
        concl = ("No mejora la calidad: el cooldown quita algunas entradas buenas. "
                 "Revisar si conviene un cooldown mas corto.")
    print(concl)
    print("\nGrafico guardado: frecuencia_equity.png")
    print("#" * 60)


if __name__ == "__main__":
    main()
