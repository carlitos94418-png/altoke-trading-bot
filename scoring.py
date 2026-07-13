# ============================================================
#  Sistema de puntuacion 0 a 100  (XAU/USD)  -  v2 OPTIMIZADA
#  (validada en backtest out-of-sample: PF 1.94, WR 65% fuera de muestra)
#  Pesos:
#    Tendencia (1H + 4H) ...... 30
#    Estructura (BOS/CHOCH) ... 35
#    Soportes/Resistencias .... 20
#    Volumen ..................  5
#    Liquidez (barridos) ......  5
#    Noticias .................  5
#  Total .................... 100
# ============================================================


import config

_NINGUNA = {"direccion": "ninguna", "sesgo": "neutral", "score": 0,
            "desglose": {"tendencia": 0, "estructura": 0, "volumen": 0,
                         "liquidez": 0, "noticias": 0, "sr": 0}}


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _decidir_sesgo(t1h, t4h, estructura, barrido):
    """Direccion principal: manda el 4H (tendencia principal)."""
    if t4h["direccion"] in ("alcista", "bajista"):
        return t4h["direccion"]
    if t1h["direccion"] in ("alcista", "bajista"):
        return t1h["direccion"]
    if estructura["sesgo"] in ("alcista", "bajista"):
        return estructura["sesgo"]
    if barrido["sesgo"] in ("alcista", "bajista"):
        return barrido["sesgo"]
    return None


def _puntuar_tendencia(t1h, t4h, sesgo):
    d1, d4 = t1h["direccion"], t4h["direccion"]
    f1, f4 = t1h["fuerza"], t4h["fuerza"]
    if d4 == sesgo and d1 == sesgo:
        return 30 if (f4 == "fuerte" and f1 == "fuerte") else 25
    if d4 == sesgo and d1 == "lateral":
        return 19
    if d4 == "lateral" and d1 == sesgo:
        return 14
    if d4 == sesgo and d1 != sesgo:        # 1H en contra del 4H
        return 12
    return 7                                # 4H no acompana


def _puntuar_estructura(estructura, sesgo):
    align = estructura["sesgo"] == sesgo
    ev = estructura["evento"]
    if ev == "BOS" and align:
        return 35
    if ev == "CHOCH" and align:
        return 26
    if ev == "ninguno" and align:
        return 18
    if not align and estructura["sesgo"] in ("alcista", "bajista"):
        return 6
    return 12


def _puntuar_sr(direccion, sr, atr):
    """Premia FUERTE entrar cerca de un nivel con espacio para correr."""
    precio = sr["precio"]
    soporte = sr["soporte_cercano"]
    resistencia = sr["resistencia_cercana"]
    if atr <= 0:
        return 10
    if direccion == "compra":
        cerca = soporte is not None and (precio - soporte) <= 1.0 * atr
        espacio = (resistencia - precio) if resistencia is not None else 99 * atr
    else:
        cerca = resistencia is not None and (resistencia - precio) <= 1.0 * atr
        espacio = (precio - soporte) if soporte is not None else 99 * atr
    p = 14 if cerca else 8
    if espacio >= 2.0 * atr:
        p += 6
    elif espacio < 1.0 * atr:
        p -= 6
    return _clamp(p, 0, 20)


def _puntuar_volumen(volumen):
    return {"muy alto": 5, "alto": 4, "normal": 3,
            "bajo": 1, "sin datos": 3}.get(volumen["estado"], 3)


def _puntuar_liquidez(barrido, sesgo):
    """CORREGIDO (backtest): entrada calmada = bueno; barrido en la vela = malo."""
    if barrido["sesgo"] == sesgo:
        return 1                             # barrido a favor en la vela (ruidoso)
    if barrido["sesgo"] in ("alcista", "bajista"):
        return 0                             # barrido en contra
    return 5                                 # sin barrido (entrada calmada)


def _puntuar_noticias(noticias):
    return {"bajo": 5, "alto": 0, "desconocido": 3}.get(noticias["riesgo"], 3)


def calcular_score(t1h, t4h, estructura, volumen, barrido, noticias, sr, atr):
    """Devuelve direccion (compra/venta/ninguna), score y desglose."""
    d4 = t4h["direccion"]
    if getattr(config, "ENABLE_SHORTS", False):
        # LONG + SHORT: exige una tendencia 4H clara (alcista o bajista)
        if d4 == "lateral":
            return dict(_NINGUNA)
    else:
        # LONG ONLY: solo compras y solo con 4H alcista
        if d4 != "alcista":
            return dict(_NINGUNA)

    sesgo = _decidir_sesgo(t1h, t4h, estructura, barrido)
    if sesgo is None:
        return dict(_NINGUNA)

    direccion = "compra" if sesgo == "alcista" else "venta"

    p_tend = _puntuar_tendencia(t1h, t4h, sesgo)
    p_est = _puntuar_estructura(estructura, sesgo)
    p_sr = _puntuar_sr(direccion, sr, atr)
    p_vol = _puntuar_volumen(volumen)
    p_liq = _puntuar_liquidez(barrido, sesgo)
    p_news = _puntuar_noticias(noticias)

    score = _clamp(int(round(p_tend + p_est + p_sr + p_vol + p_liq + p_news)), 0, 100)

    return {
        "direccion": direccion,
        "sesgo": sesgo,
        "score": score,
        "desglose": {
            "tendencia": int(round(p_tend)),
            "estructura": int(round(p_est)),
            "volumen": int(round(p_vol)),
            "liquidez": int(round(p_liq)),
            "noticias": int(round(p_news)),
            "sr": int(round(p_sr)),
        },
    }
