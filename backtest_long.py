# ============================================================
#  BACKTEST  -  Estrategia LONG ONLY (solo compras) XAU/USD
#  Solo opera cuando la Tendencia 4H es alcista y score > 90.
#  Datos reales GC=F (~2.4 anios, 1H). Sin lookahead.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pandas as pd
from validacion import preparar
from backtest import generar, score_v2, estadisticas, graficos

NINGUNA = {"direccion": "ninguna", "sesgo": "neutral", "score": 0,
           "desglose": {"tendencia": 0, "estructura": 0, "volumen": 0,
                        "liquidez": 0, "noticias": 0, "sr": 0}}


def score_long(t1h, t4h, est, vol, bar, noticias, sr, atr):
    """v2 optimizada pero SOLO compras y exigiendo Tendencia 4H alcista."""
    if t4h["direccion"] != "alcista":
        return dict(NINGUNA)
    r = score_v2(t1h, t4h, est, vol, bar, noticias, sr, atr)
    if r["direccion"] != "compra":
        return dict(NINGUNA)
    return r


def main():
    print("Preparando datos reales (GC=F, 1H, ~2.4 anios)...")
    df, args = preparar()
    trades = generar(*args, score_min=90, scorer=score_long)
    st = estadisticas(trades)

    print("\n" + "#" * 56)
    print("  BACKTEST LONG ONLY (solo compras) - XAU/USD")
    print("#" * 56)
    print(f"Periodo: {df.index.min().date()} -> {df.index.max().date()} | "
          f"{len(df)} velas 1H | riesgo 100 USD/trade")
    if not st.get("n"):
        print("Sin senales.")
        return

    print("\n=== ESTADISTICAS ===")
    print(f"Numero de senales ....... {st['n']}   (todas COMPRA)")
    print(f"Ganadoras / Perdedoras .. {st['ganadoras']} / {st['perdedoras']}")
    print(f"Winrate ................. {st['winrate']:.1f}%")
    print(f"Profit Factor ........... {st['pf']:.2f}")
    print(f"R:R promedio ............ {st['rr']:.2f}")
    print(f"Expectativa / trade ..... {st['expectancy_R']:+.3f} R")
    print(f"Ganancia neta ........... {st['neto_R']:+.1f} R   ({st['neto_usd']:+.0f} USD)")
    print(f"Drawdown maximo ......... {st['max_dd_R']:.1f} R   ({st['max_dd_usd']:.0f} USD)")
    print(f"Mejor mes / Peor mes .... {st['mejor_mes']:+.1f}R ({st['mejor_mes_k']})  /  "
          f"{st['peor_mes']:+.1f}R ({st['peor_mes_k']})")

    # --- Rentabilidad anual ---
    serie = pd.Series([t["R"] for t in trades],
                      index=pd.to_datetime([t["salida_t"] for t in trades]))
    print("\n=== RENTABILIDAD ANUAL ===")
    print(f"{'Anio':>6}{'trades':>8}{'WR':>8}{'neto R':>9}{'neto USD':>10}")
    for y, grupo in serie.groupby(serie.index.year):
        n = len(grupo)
        wr = 100.0 * (grupo > 0).mean()
        print(f"{y:>6}{n:>8}{wr:>7.1f}%{grupo.sum():>9.1f}{grupo.sum() * 100:>10.0f}")

    graficos(st, trades, "long")
    print("\n=== EQUITY CURVE ===")
    print("Grafico guardado: long_equity.png (+ long_drawdown / long_mensual / long_winrate_score)")
    print("\nUltimas 8 senales:")
    for t in trades[-8:]:
        print(f"  {str(t['entrada_t'])[:16]} | COMPRA sc {t['score']} | "
              f"E {t['entry']} SL {t['sl']} TP2 {t['tp2']} | {t['motivo']} -> {t['R']:+.2f}R")
    print("#" * 56)


if __name__ == "__main__":
    main()
