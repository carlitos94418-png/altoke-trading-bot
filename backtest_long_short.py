# ============================================================
#  BACKTEST COMPARATIVO
#  A) ACTUAL : solo LONG + horario 08-12 NY + score>90
#  B) NUEVA  : LONG + SHORT + 24 horas + score>90
#  (Mismo score, mismos filtros, cooldown 4h, 1 posicion, exp 48h.)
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
from backtest import generar, estadisticas, score_v2
from backtest_long import score_long, NINGUNA

CARPETA = __file__.rsplit("\\", 1)[0]
THR = 90
COOLDOWN = 4


def score_2dir(t1h, t4h, est, vol, bar, noticias, sr, atr):
    """LONG + SHORT: exige tendencia 4H clara (alcista->long, bajista->short)."""
    if t4h["direccion"] == "lateral":
        return dict(NINGUNA)
    return score_v2(t1h, t4h, est, vol, bar, noticias, sr, atr)


def main():
    print("Preparando datos reales (GC=F, 1H, ~2.4 anios)...")
    df, args = preparar()
    meses = (df.index.max() - df.index.min()).days / 30.44

    A = generar(*args, score_min=THR, scorer=score_long,
                hora_ini=8, hora_fin=12, cooldown_bars=COOLDOWN)   # actual
    B = generar(*args, score_min=THR, scorer=score_2dir,
                cooldown_bars=COOLDOWN)                            # nueva
    sA, sB = estadisticas(A), estadisticas(B)

    print("\n" + "#" * 60)
    print("  A) SOLO LONG + horario   vs   B) LONG+SHORT + 24h")
    print("#" * 60)
    print(f"{'Metrica':<26}{'A: actual':>16}{'B: nueva':>16}")
    print("-" * 58)

    def fila(nom, k, fmt):
        a = format(sA[k], fmt) if sA.get("n") else "-"
        b = format(sB[k], fmt) if sB.get("n") else "-"
        print(f"{nom:<26}{a:>16}{b:>16}")

    fila("Numero de senales", "n", "d")
    print(f"{'  -> LONG / SHORT':<26}"
          f"{str(sA.get('compras',0))+' / '+str(sA.get('ventas',0)):>16}"
          f"{str(sB.get('compras',0))+' / '+str(sB.get('ventas',0)):>16}")
    a_mes = (sA['n'] / meses) if sA.get('n') else 0
    b_mes = (sB['n'] / meses) if sB.get('n') else 0
    print(f"{'Operaciones por mes':<26}{a_mes:>16.1f}{b_mes:>16.1f}")
    fila("Winrate %", "winrate", ".1f")
    fila("Profit Factor", "pf", ".2f")
    fila("Drawdown maximo R", "max_dd_R", ".1f")
    fila("Ganancia neta R", "neto_R", "+.1f")
    fila("Ganancia neta USD", "neto_usd", "+.0f")
    fila("Expectativa R/trade", "expectancy_R", "+.3f")
    print("-" * 58)

    # Equity curves
    plt.figure(figsize=(10, 4.6))
    if sA.get("n"):
        plt.plot(np.cumsum([t["R"] for t in A]), label=f"A: solo LONG (n={sA['n']})",
                 color="#888888", linewidth=1.7)
    if sB.get("n"):
        plt.plot(np.cumsum([t["R"] for t in B]), label=f"B: LONG+SHORT 24h (n={sB['n']})",
                 color="#1f8a4c", linewidth=1.8)
    plt.axhline(0, color="gray", linewidth=.7)
    plt.title("Equity: A (solo long) vs B (long+short 24h) - R acumulado")
    plt.xlabel("Trade #"); plt.ylabel("R acumulado")
    plt.legend(); plt.grid(alpha=.3); plt.tight_layout()
    plt.savefig(CARPETA + "\\longshort_equity.png", dpi=120); plt.close()

    # Stats de SHORTS solos (en B)
    shorts = [t for t in B if t["dir"] == "venta"]
    longs = [t for t in B if t["dir"] == "compra"]
    sSh, sLo = estadisticas(shorts), estadisticas(longs)
    print("\n=== Dentro de B: desempeno por lado ===")
    if sLo.get("n"):
        print(f"LONGS : n={sLo['n']:>3} | WR {sLo['winrate']:.1f}% | PF {sLo['pf']:.2f} | neto {sLo['neto_R']:+.1f}R")
    if sSh.get("n"):
        print(f"SHORTS: n={sSh['n']:>3} | WR {sSh['winrate']:.1f}% | PF {sSh['pf']:.2f} | neto {sSh['neto_R']:+.1f}R")

    print("\n=== VEREDICTO ===")
    if sB.get("n") and sA.get("n"):
        print(f"B tiene {sB['n']-sA['n']:+d} senales mas que A "
              f"({a_mes:.1f} -> {b_mes:.1f} por mes).")
        if sB["pf"] >= sA["pf"] - 0.1 and sB["expectancy_R"] >= sA["expectancy_R"] - 0.03:
            print("La calidad se MANTIENE: mas oportunidades sin perder ventaja. OK incluir shorts/24h.")
        else:
            print("OJO: la calidad BAJA con B (menor PF/expectativa). Mas senales pero peores.")
        if sSh.get("n") and sSh["pf"] < 1.0:
            print(f"-> Los SHORTS pierden (PF {sSh['pf']:.2f}): son los que arrastran la calidad hacia abajo.")
    print("\nGrafico: longshort_equity.png")
    print("#" * 60)


if __name__ == "__main__":
    main()
