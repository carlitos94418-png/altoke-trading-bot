# ============================================================
#  Ultimas 50 operaciones del backtest (v2 optimizada, score>90)
#  Datos reales GC=F. Imprime tabla + guarda CSV.
# ============================================================
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import csv
from validacion import preparar
from backtest import generar, score_v2

RIESGO_USD = 100.0   # 1R = 100 USD

MOTIVO = {
    "tp2": "TP2 GANADA",
    "be":  "TP1+BE",      # toco TP1 (+0.5R) y cerro resto en breakeven
    "sl":  "SL PERDIDA",
    "timeout": "TIMEOUT",
    "invalido": "INVALIDO",
}


def main():
    print("Preparando datos reales y generando operaciones...")
    df, args = preparar()
    trades = generar(*args, score_min=90, scorer=score_v2)
    print(f"Total de operaciones en el backtest (score>90): {len(trades)}")

    ult = trades[-50:]
    print(f"\nMostrando las ultimas {len(ult)}:\n")

    cab = (f"{'#':>3} {'FECHA ENTRADA':<16} {'DIR':<6} {'ENTRADA':>9} "
           f"{'STOP':>9} {'TP1':>9} {'TP2':>9} {'RESULTADO':<11} {'SCORE':>5} "
           f"{'R':>7} {'USD':>8}")
    print(cab)
    print("-" * len(cab))

    n0 = len(trades) - len(ult)
    total_R = 0.0
    gan = per = 0
    filas_csv = []
    for j, t in enumerate(ult, start=1):
        res = MOTIVO.get(t["motivo"], t["motivo"])
        usd = t["R"] * RIESGO_USD
        total_R += t["R"]
        if t["R"] > 0:
            gan += 1
        elif t["R"] < 0:
            per += 1
        fecha = str(t["entrada_t"])[:16]
        print(f"{n0 + j:>3} {fecha:<16} {t['dir'].upper():<6} {t['entry']:>9.2f} "
              f"{t['sl']:>9.2f} {t['tp1']:>9.2f} {t['tp2']:>9.2f} {res:<11} "
              f"{t['score']:>5} {t['R']:>+7.2f} {usd:>+8.0f}")
        filas_csv.append({
            "fecha_entrada": fecha, "fecha_salida": str(t["salida_t"])[:16],
            "direccion": t["dir"], "entrada": t["entry"], "stop_loss": t["sl"],
            "tp1": t["tp1"], "tp2": t["tp2"], "resultado": res,
            "score": t["score"], "R": round(t["R"], 2), "usd": round(usd, 0),
        })

    print("-" * len(cab))
    print(f"RESUMEN ultimas 50:  {gan} ganadas / {per} perdidas  |  "
          f"neto {total_R:+.2f} R  ({total_R * RIESGO_USD:+.0f} USD)")

    ruta = __file__.rsplit("\\", 1)[0] + "\\ultimas_50_operaciones.csv"
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas_csv[0].keys()))
        w.writeheader()
        w.writerows(filas_csv)
    print(f"\nCSV guardado -> {ruta}")


if __name__ == "__main__":
    main()
