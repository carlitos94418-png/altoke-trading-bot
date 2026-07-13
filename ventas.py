# ============================================================
#  Todas las operaciones de VENTA del backtest (v2, score>90)
#  Stats propias de las ventas: total, winrate, PF, drawdown.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import csv
from validacion import preparar
from backtest import generar, score_v2, estadisticas

RIESGO_USD = 100.0
MOTIVO = {"tp2": "TP2 GANADA", "be": "TP1+BE", "sl": "SL PERDIDA",
          "timeout": "TIMEOUT", "invalido": "INVALIDO"}


def main():
    print("Preparando datos reales y generando operaciones...")
    df, args = preparar()
    trades = generar(*args, score_min=90, scorer=score_v2)
    ventas = [t for t in trades if t["dir"] == "venta"]
    compras = [t for t in trades if t["dir"] == "compra"]

    st = estadisticas(ventas)
    print("\n" + "=" * 56)
    print(" ESTADISTICAS DE LAS VENTAS (backtest v2, score>90)")
    print("=" * 56)
    print(f" Operaciones totales backtest .. {len(trades)}")
    print(f"   Compras ..................... {len(compras)}")
    print(f"   VENTAS ...................... {len(ventas)}")
    if st.get("n"):
        print(f" Ventas ganadoras .............. {st['ganadoras']}")
        print(f" Ventas perdedoras ............. {st['perdedoras']}")
        print(f" Winrate ventas ................ {st['winrate']:.1f}%")
        print(f" Profit Factor ventas .......... {st['pf']:.2f}")
        print(f" Drawdown maximo ventas ........ {st['max_dd_R']:.1f} R "
              f"({st['max_dd_usd']:.0f} USD)")
        print(f" Neto ventas ................... {st['neto_R']:+.1f} R "
              f"({st['neto_usd']:+.0f} USD)")
        print(f" Expectativa por venta ......... {st['expectancy_R']:+.3f} R")
    print("=" * 56)

    if not ventas:
        print("\nNo hubo ventas con score>90 en el periodo (oro 100% alcista).")
        return

    cab = (f"{'#':>3} {'FECHA':<16} {'ENTRADA':>9} {'STOP':>9} {'TP1':>9} "
           f"{'TP2':>9} {'RESULTADO':<11} {'SC':>3} {'R':>7} {'USD':>7}")
    print("\n" + cab)
    print("-" * len(cab))
    filas = []
    for j, t in enumerate(ventas, start=1):
        res = MOTIVO.get(t["motivo"], t["motivo"])
        usd = t["R"] * RIESGO_USD
        fecha = str(t["entrada_t"])[:16]
        print(f"{j:>3} {fecha:<16} {t['entry']:>9.2f} {t['sl']:>9.2f} "
              f"{t['tp1']:>9.2f} {t['tp2']:>9.2f} {res:<11} {t['score']:>3} "
              f"{t['R']:>+7.2f} {usd:>+7.0f}")
        filas.append({"fecha": fecha, "direccion": "venta", "entrada": t["entry"],
                      "stop_loss": t["sl"], "tp1": t["tp1"], "tp2": t["tp2"],
                      "resultado": res, "score": t["score"],
                      "R": round(t["R"], 2), "usd": round(usd, 0)})

    ruta = __file__.rsplit("\\", 1)[0] + "\\operaciones_venta.csv"
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader(); w.writerows(filas)
    print(f"\nCSV guardado -> {ruta}")


if __name__ == "__main__":
    main()
