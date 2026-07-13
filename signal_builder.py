# ============================================================
#  Construccion de la senal y el mensaje (Telegram)
# ============================================================
import config


def _nivel_confianza(score):
    if score >= 90:
        return "MUY ALTA"
    if score >= 85:
        return "ALTA"
    return "MEDIA-ALTA"


def construir_senal(resultado, t4h, t1h, estructura, volumen, barrido,
                    noticias, sr, atr, precio_entrada, par=None):
    """Calcula entrada (15M), SL, TP1, TP2 y arma la razon de la senal.
    'par' = dict del par (mt5/etiqueta/digits). Redondea segun sus decimales."""
    par = par or {}
    dig = int(par.get("digits", 2))          # oro=2, forex=5
    simbolo = par.get("mt5", getattr(config, "SIMBOLO_MT5", "GOLD"))
    etiqueta = par.get("etiqueta", "XAU/USD")
    direccion = resultado["direccion"]
    score = resultado["score"]
    entrada = precio_entrada

    if direccion == "compra":
        sl = entrada - config.ATR_SL * atr
        tp1 = entrada + config.ATR_TP1 * atr
        tp2 = entrada + config.ATR_TP2 * atr
    else:  # venta
        sl = entrada + config.ATR_SL * atr
        tp1 = entrada - config.ATR_TP1 * atr
        tp2 = entrada - config.ATR_TP2 * atr

    # ---- Razon de la senal ----
    partes = []
    partes.append(f"Tendencia 4H {t4h['direccion']} ({t4h['fuerza']}).")
    partes.append(f"Confirmacion 1H {t1h['direccion']} ({t1h['fuerza']}).")
    if estructura["evento"] != "ninguno":
        partes.append("Entrada 15M: " + estructura["detalle"])
    else:
        partes.append(f"Entrada 15M: estructura {estructura['tendencia_estructural']}.")
    if barrido["barrido"]:
        partes.append(barrido["detalle"])
    partes.append(f"Volumen {volumen['estado']}.")
    partes.append(noticias["detalle"])
    if sr["soporte_cercano"] is not None:
        partes.append(f"Soporte: {sr['soporte_cercano']}.")
    if sr["resistencia_cercana"] is not None:
        partes.append(f"Resistencia: {sr['resistencia_cercana']}.")
    razon = " ".join(partes)

    return {
        "simbolo": simbolo,
        "etiqueta": etiqueta,
        "direccion": direccion,
        "score": score,
        "confianza": _nivel_confianza(score),
        "entrada": round(entrada, dig),
        "sl": round(sl, dig),
        "tp1": round(tp1, dig),
        "tp2": round(tp2, dig),
        "desglose": resultado["desglose"],
        "razon": razon,
    }


def formatear_mensaje(senal, hora_ny=None, fecha=None):
    """Mensaje para Telegram (LONG ONLY, con hora de Nueva York)."""
    d = senal["desglose"]
    cab = ""
    if hora_ny:
        cab += f"🕒 {hora_ny} (Nueva York)\n"
    if fecha:
        cab += f"📅 {fecha}\n"

    etiqueta = senal.get("etiqueta", "XAU/USD")
    if senal["direccion"] == "compra":
        titulo = f"📈 {etiqueta} — COMPRA (LONG) 🟢"
    else:
        titulo = f"📉 {etiqueta} — VENTA (SHORT) 🔴"

    msg = (
        f"{cab}"
        f"{titulo}\n"
        f"🎯 Score: {senal['score']}/100 ({senal['confianza']})\n\n"
        f"💰 Entrada: {senal['entrada']}\n"
        f"🛑 Stop Loss: {senal['sl']}\n"
        f"✅ Take Profit 1: {senal['tp1']}\n"
        f"✅ Take Profit 2: {senal['tp2']}\n\n"
        f"🧠 {senal['razon']}\n\n"
        f"— Puntuacion —\n"
        f"Tendencia {d['tendencia']}/30 · Estructura {d['estructura']}/35 · "
        f"S/R {d['sr']}/20\n"
        f"Volumen {d['volumen']}/5 · Liquidez {d['liquidez']}/5 · "
        f"Noticias {d['noticias']}/5\n\n"
        f"⚠️ Senal informativa. El bot NO ejecuta operaciones."
    )
    return msg
