# ============================================================
#  REPORTE SEMANAL — BOT TRADER GPT
#  Genera estadísticas y manda resumen por WhatsApp.
#  Uso: python reporte.py            → reporte de los ultimos 7 dias
#       python reporte.py --mes      → reporte del mes actual
#       python reporte.py --total    → reporte historico completo
#       python reporte.py --cerrar   → cerrar señal pendiente manualmente
# ============================================================
import sys
import os
import argparse
from datetime import datetime, timezone, timedelta

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from tracker import cargar, calcular_stats, actualizar_resultado
from whatsapp_green import enviar_whatsapp
import config

RIESGO = getattr(config, "RIESGO_USD_POR_TRADE", 100)


def _emoji_resultado(res):
    return {"tp2": "✅", "tp1be": "⚡", "sl": "❌", "be": "🟡", "pendiente": "⏳"}.get(res, "❓")


def _filtrar_por_periodo(senales, dias=7):
    """Filtra señales de los últimos N días."""
    corte = datetime.now(timezone.utc) - timedelta(days=dias)
    out = []
    for s in senales:
        try:
            f = datetime.fromisoformat(s["fecha"])
            if f >= corte:
                out.append(s)
        except Exception:
            pass
    return out


def _filtrar_mes_actual(senales):
    now = datetime.now(timezone.utc)
    return [s for s in senales
            if datetime.fromisoformat(s["fecha"]).month == now.month
            and datetime.fromisoformat(s["fecha"]).year == now.year]


def generar_reporte(senales, titulo="REPORTE SEMANAL"):
    """Genera el texto del reporte."""
    st = calcular_stats(senales, RIESGO)

    lines = []
    p = lines.append

    p(f"📊 {titulo}")
    p(f"BOT TRADER GPT — XAU/USD")
    p(f"📅 {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    p("")

    if not st:
        p("Sin operaciones cerradas en este periodo.")
        return "\n".join(lines)

    # Resumen general
    p("═══ RESUMEN ═══")
    p(f"📈 Total señales:    {st['n_total']}")
    p(f"✅ Cerradas:         {st['n_cerradas']}")
    p(f"⏳ Pendientes:       {st['n_pendientes']}")
    p(f"🟢 Ganadoras:        {st['ganadoras']}")
    p(f"🔴 Perdedoras:       {st['perdedoras']}")
    p("")

    # KPIs
    p("═══ KPIs ═══")
    wr_emoji = "🟢" if st["winrate"] >= 55 else "🟡" if st["winrate"] >= 45 else "🔴"
    pf_emoji = "🟢" if (st["pf"] or 0) >= 1.5 else "🟡" if (st["pf"] or 0) >= 1.0 else "🔴"
    p(f"{wr_emoji} Winrate:          {st['winrate']:.1f}%")
    p(f"{pf_emoji} Profit Factor:    {st['pf']:.2f}" if st["pf"] else "PF: — (sin pérdidas)")
    p(f"🎯 Expectativa:     {st['expectativa']:+.3f}R / trade")
    p(f"💰 Ganancia neta:   {st['neto_R']:+.1f}R  (${st['neto_usd']:+.0f})")
    p(f"📉 Drawdown máx:    {st['max_dd_R']:.1f}R  (${st['max_dd_usd']:.0f})")
    p(f"📊 LONG/SHORT:      {st['longs']} / {st['shorts']}")
    p("")

    # Por rango de score
    if st["por_score"]:
        p("═══ POR SCORE ═══")
        for rango, d in sorted(st["por_score"].items()):
            barra = "🟢" if d["wr"] >= 60 else "🟡" if d["wr"] >= 45 else "🔴"
            p(f"{barra} Score {rango}: n={d['n']} WR={d['wr']:.0f}% neto={d['neto']:+.1f}R")
        p("")

    # Ultimas 5 señales
    cerradas = [s for s in senales
                if s["resultado"] != "pendiente" and s["R"] is not None][-5:]
    if cerradas:
        p("═══ ÚLTIMAS OPERACIONES ═══")
        for s in reversed(cerradas):
            fecha = s["fecha"][:10]
            emoji = _emoji_resultado(s["resultado"])
            dir_ = "↑" if s["direccion"] == "compra" else "↓"
            p(f"{emoji} {fecha} {dir_} E={s['entrada']} sc={s['score']} {s['R']:+.1f}R")
        p("")

    # Veredicto
    p("═══ VEREDICTO ═══")
    if st["neto_R"] > 0 and st["winrate"] >= 55:
        p("✅ Semana POSITIVA — estrategia funcionando bien.")
    elif st["neto_R"] > 0:
        p("🟡 Semana positiva pero winrate bajo — ok si el R:R compensa.")
    elif st["n_cerradas"] < 5:
        p("⏳ Pocas operaciones — muestra insuficiente para concluir.")
    else:
        p("🔴 Semana negativa — revisar configuración o esperar mejor mercado.")

    p("")
    p("⚠️ Bot informativo. No ejecuta operaciones.")

    return "\n".join(lines)


def cerrar_manualmente():
    """CLI para cerrar señales pendientes."""
    data = cargar()
    pendientes = [s for s in data if s["resultado"] == "pendiente"]
    if not pendientes:
        print("No hay señales pendientes.")
        return
    print(f"\nSeñales pendientes ({len(pendientes)}):")
    for i, s in enumerate(pendientes):
        print(f"  {i+1}) {s['id']} | {s['direccion'].upper()} E={s['entrada']} "
              f"SL={s['sl']} TP1={s['tp1']} TP2={s['tp2']} sc={s['score']}")
    try:
        n = int(input("\n¿Cuál cerrar? (número): ")) - 1
        s = pendientes[n]
        print("Resultado: 1=TP2  2=TP1+BE  3=SL  4=Breakeven")
        r = int(input("Elige: "))
        res = {1: "tp2", 2: "tp1be", 3: "sl", 4: "be"}.get(r)
        if res:
            actualizar_resultado(s["id"], res)
            print(f"✅ Señal cerrada como: {res}")
        else:
            print("Opción inválida.")
    except Exception as e:
        print(f"Error: {e}")


def main():
    parser = argparse.ArgumentParser(description="Reporte BOT TRADER GPT")
    parser.add_argument("--mes",    action="store_true", help="Reporte del mes actual")
    parser.add_argument("--total",  action="store_true", help="Reporte histórico completo")
    parser.add_argument("--cerrar", action="store_true", help="Cerrar señal pendiente manualmente")
    parser.add_argument("--enviar", action="store_true", help="Enviar reporte por WhatsApp")
    args = parser.parse_args()

    if args.cerrar:
        cerrar_manualmente()
        return

    todas = cargar()

    if args.total:
        senales = todas
        titulo = "REPORTE HISTÓRICO COMPLETO"
    elif args.mes:
        senales = _filtrar_mes_actual(todas)
        mes = datetime.now().strftime("%B %Y")
        titulo = f"REPORTE MENSUAL — {mes.upper()}"
    else:
        senales = _filtrar_por_periodo(todas, 7)
        titulo = "REPORTE SEMANAL"

    reporte = generar_reporte(senales, titulo)
    print("\n" + reporte + "\n")

    # Guardar en archivo
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "ultimo_reporte.txt")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(reporte)
    print(f"Guardado: {ruta}")

    # Enviar por WhatsApp
    if args.enviar:
        ok = enviar_whatsapp(reporte)
        print("WhatsApp:", "OK" if ok else "FALLO")
    else:
        resp = input("\n¿Enviar por WhatsApp? (s/n): ").strip().lower()
        if resp == "s":
            ok = enviar_whatsapp(reporte)
            print("WhatsApp:", "OK" if ok else "FALLO")


if __name__ == "__main__":
    main()
