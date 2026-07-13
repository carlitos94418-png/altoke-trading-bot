# ============================================================
#  Estructura de mercado (SMC):
#  Swings (max/min), BOS, CHOCH, Soportes/Resistencias y Barridos de liquidez
# ============================================================


def detectar_swings(df, izquierda=3, derecha=3):
    """Devuelve listas de swing highs y swing lows como (indice, precio)."""
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)
    swing_highs, swing_lows = [], []

    for i in range(izquierda, n - derecha):
        vh = highs[i - izquierda:i + derecha + 1]
        vl = lows[i - izquierda:i + derecha + 1]
        # Es swing high si el centro es el maximo de la ventana
        if highs[i] == vh.max() and vh.argmax() == izquierda:
            swing_highs.append((i, float(highs[i])))
        # Es swing low si el centro es el minimo de la ventana
        if lows[i] == vl.min() and vl.argmin() == izquierda:
            swing_lows.append((i, float(lows[i])))

    return swing_highs, swing_lows


def analizar_estructura(df):
    """Determina la estructura actual y si hubo BOS o CHOCH."""
    swing_highs, swing_lows = detectar_swings(df)
    cierre = float(df["Close"].iloc[-1])

    res = {
        "evento": "ninguno",      # BOS / CHOCH / ninguno
        "sesgo": "neutral",       # alcista / bajista / neutral
        "tendencia_estructural": "lateral",
        "ultimo_high": None,
        "ultimo_low": None,
        "detalle": "",
    }

    if len(swing_highs) < 2 or len(swing_lows) < 2:
        res["detalle"] = "Datos insuficientes para leer la estructura."
        return res

    uh, uh_prev = swing_highs[-1][1], swing_highs[-2][1]
    ul, ul_prev = swing_lows[-1][1], swing_lows[-2][1]
    res["ultimo_high"] = uh
    res["ultimo_low"] = ul

    hh, hl = uh > uh_prev, ul > ul_prev   # higher high / higher low
    lh, ll = uh < uh_prev, ul < ul_prev   # lower high / lower low
    if hh and hl:
        tendencia = "alcista"
    elif lh and ll:
        tendencia = "bajista"
    else:
        tendencia = "lateral"
    res["tendencia_estructural"] = tendencia

    if cierre > uh:
        # Rompio el ultimo maximo
        if tendencia == "bajista":
            res.update(evento="CHOCH", sesgo="alcista",
                       detalle="CHOCH alcista: rompio el ultimo maximo tras tendencia bajista (posible cambio a alcista).")
        else:
            res.update(evento="BOS", sesgo="alcista",
                       detalle="BOS alcista: rompio el ultimo maximo (continuacion alcista).")
    elif cierre < ul:
        # Rompio el ultimo minimo
        if tendencia == "alcista":
            res.update(evento="CHOCH", sesgo="bajista",
                       detalle="CHOCH bajista: rompio el ultimo minimo tras tendencia alcista (posible cambio a bajista).")
        else:
            res.update(evento="BOS", sesgo="bajista",
                       detalle="BOS bajista: rompio el ultimo minimo (continuacion bajista).")
    else:
        res.update(evento="ninguno", sesgo=tendencia,
                   detalle=f"Sin ruptura reciente. Estructura {tendencia}.")

    return res


def soportes_resistencias(df, n_niveles=3, precio=None):
    """Niveles de soporte (debajo) y resistencia (encima) mas cercanos.

    'precio' permite medir los niveles (zonas fuertes del df, ej. 1H)
    respecto al precio de entrada (ej. el cierre de 15M).
    """
    swing_highs, swing_lows = detectar_swings(df)
    precio = float(precio) if precio is not None else float(df["Close"].iloc[-1])

    resistencias = sorted({round(p, 2) for _, p in swing_highs if p > precio})
    soportes = sorted({round(p, 2) for _, p in swing_lows if p < precio}, reverse=True)

    return {
        "precio": precio,
        "soporte_cercano": soportes[0] if soportes else None,
        "resistencia_cercana": resistencias[0] if resistencias else None,
        "soportes": soportes[:n_niveles],
        "resistencias": resistencias[:n_niveles],
    }


def detectar_barrido(df):
    """Detecta barrido de liquidez en la ultima vela (caza de stops)."""
    swing_highs, swing_lows = detectar_swings(df)
    res = {"barrido": False, "tipo": None, "sesgo": "neutral",
           "detalle": "Sin barrido de liquidez reciente."}

    if not swing_highs or not swing_lows:
        res["detalle"] = "Sin swings para evaluar barridos."
        return res

    ultima = df.iloc[-1]
    nivel_high = swing_highs[-1][1]
    nivel_low = swing_lows[-1][1]

    # Barrido por arriba: la mecha supera el maximo pero cierra debajo -> presion bajista
    if float(ultima["High"]) > nivel_high and float(ultima["Close"]) < nivel_high:
        res.update(barrido=True, tipo="alta", sesgo="bajista",
                   detalle="Barrido de liquidez por ARRIBA: supero el maximo y cerro debajo (posible venta).")
    # Barrido por abajo: la mecha perfora el minimo pero cierra encima -> presion alcista
    elif float(ultima["Low"]) < nivel_low and float(ultima["Close"]) > nivel_low:
        res.update(barrido=True, tipo="baja", sesgo="alcista",
                   detalle="Barrido de liquidez por ABAJO: perforo el minimo y cerro encima (posible compra).")

    return res
