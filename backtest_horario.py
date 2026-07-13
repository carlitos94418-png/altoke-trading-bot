# ============================================================
#  BACKTEST COMPARATIVO - Filtro horario (LONG ONLY XAU/USD)
#  ESCENARIO A: sin filtro horario.
#  ESCENARIO B: solo entradas 08:00-12:00 hora de Nueva York.
#  Mismo umbral (config.SCORE_MINIMO) y misma estrategia LONG ONLY.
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


def main():
    print("Preparando datos reales (GC=F, 1H, ~2.4 anios)...")
    df, args = preparar()
    thr = config.SCORE_MINIMO

    A = generar(*args, score_min=thr, scorer=score_long)                       # sin filtro
    B = generar(*args, score_min=thr, scorer=score_long, hora_ini=8, hora_fin=12)  # 08-12 NY
    sA, sB = estadisticas(A), estadisticas(B)

    print("\n" + "#" * 60)
    print(f"  FILTRO HORARIO (08:00-12:00 NY) - LONG ONLY, score>{thr}")
    print("#" * 60)
    print(f"{'Metrica':<24}{'A: sin filtro':>16}{'B: 08-12 NY':>16}")
    print("-" * 56)

    def fila(nom, k, fmt):
        a = format(sA[k], fmt) if sA.get("n") else "-"
        b = format(sB[k], fmt) if sB.get("n") else "-"
        print(f"{nom:<24}{a:>16}{b:>16}")

    fila("Numero de senales", "n", "d")
    fila("Winrate %", "winrate", ".1f")
    fila("Profit Factor", "pf", ".2f")
    fila("Expectativa R/trade", "expectancy_R", "+.3f")
    fila("Ganancia neta R", "neto_R", "+.1f")
    fila("Ganancia neta USD", "neto_usd", "+.0f")
    fila("Drawdown maximo R", "max_dd_R", ".1f")
    print("-" * 56)

    # Equity curve comparativa
    plt.figure(figsize=(10, 4.5))
    if sA.get("n"):
        plt.plot(np.cumsum([t["R"] for t in A]), label=f"A: sin filtro (n={sA['n']})",
                 color="#888888", linewidth=1.6)
    if sB.get("n"):
        plt.plot(np.cumsum([t["R"] for t in B]), label=f"B: 08-12 NY (n={sB['n']})",
                 color="#1f8a4c", linewidth=1.8)
    plt.axhline(0, color="gray", linewidth=.7)
    plt.title("Equity curve: con vs sin filtro horario (R acumulado)")
    plt.xlabel("Trade #"); plt.ylabel("R acumulado")
    plt.legend(); plt.grid(alpha=.3); plt.tight_layout()
    plt.savefig(CARPETA + "\\horario_equity.png", dpi=120); plt.close()

    # Veredicto
    print("\n=== VEREDICTO ===")
    if not (sA.get("n") and sB.get("n")):
        print("Datos insuficientes.")
        return
    mejor_pf = "B (con filtro)" if sB["pf"] > sA["pf"] else "A (sin filtro)"
    mejor_exp = "B (con filtro)" if sB["expectancy_R"] > sA["expectancy_R"] else "A (sin filtro)"
    print(f"Mejor Profit Factor ....... {mejor_pf}  ({sB['pf']:.2f} vs {sA['pf']:.2f})")
    print(f"Mejor expectativa/trade ... {mejor_exp}  "
          f"({sB['expectancy_R']:+.3f} vs {sA['expectancy_R']:+.3f})")
    delta_pf = sB["pf"] - sA["pf"]
    if sB["expectancy_R"] > sA["expectancy_R"] and delta_pf > 0.05:
        concl = ("El filtro horario MEJORA la CALIDAD: menos senales pero cada "
                 "una vale mas (mayor PF y expectativa).")
    elif abs(delta_pf) <= 0.05:
        concl = ("El filtro horario da calidad similar pero con menos senales "
                 "(mas selectivo, menos exposicion).")
    else:
        concl = ("El filtro horario NO mejora la calidad en estos datos "
                 "(la estrategia ya filtra bien sin el).")
    print("\n" + concl)
    print("\nGrafico guardado: horario_equity.png")
    print("#" * 60)


if __name__ == "__main__":
    main()
