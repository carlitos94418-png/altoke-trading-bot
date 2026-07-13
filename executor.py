# ============================================================
#  EXECUTOR — BOT TRADER GPT
#  Abre y gestiona órdenes en MetaTrader 5 automáticamente.
#  ⚠️  SOLO opera en CUENTA_AUTORIZADA (demo). Nunca en real.
#  Multi-par: opera el simbolo que trae cada senal.
# ============================================================

from mt5_conn import get_mt5, mt5_disponible, reset_mt5

import config

MAGIC = 234567   # identificador unico para las ordenes del bot

mt5 = None       # se refresca dinamicamente en _conectar()


# ---- CONEXION (dinamica: se reconecta sola si el puente volvio) ----

def _conectar():
    """Conecta a MT5 (reconectando si hace falta) y valida la cuenta demo."""
    global mt5
    if not mt5_disponible():
        return False
    mt5 = get_mt5()                      # <- si el puente cayo/volvio, reconecta
    if mt5 is None:
        return False
    try:
        if not mt5.initialize():
            reset_mt5()
            return False
        info = mt5.account_info()
        if info is None:
            reset_mt5()
            return False
        autorizada = getattr(config, "CUENTA_AUTORIZADA", None)
        if autorizada and info.login != autorizada:
            print(f"[Executor] BLOQUEADO — cuenta {info.login} no es la demo autorizada ({autorizada}).")
            mt5.shutdown()
            return False
        return True
    except Exception as e:
        print(f"[Executor] Error conectando: {e}")
        reset_mt5()
        return False


def _desconectar():
    try:
        mt5.shutdown()
    except Exception:
        pass


# ---- CALCULO DE LOTES ----

def calcular_lotes(symbol, sl_distancia, riesgo_usd):
    """Calcula los lotes para arriesgar exactamente riesgo_usd en la operacion."""
    info = mt5.symbol_info(symbol)
    if info is None:
        return 0.01
    try:
        if info.trade_tick_size > 0:
            valor_punto = info.trade_tick_value * (info.point / info.trade_tick_size)
        else:
            valor_punto = info.trade_tick_value
        sl_puntos = sl_distancia / info.point
        if sl_puntos <= 0 or valor_punto <= 0:
            return info.volume_min
        lotes = riesgo_usd / (sl_puntos * valor_punto)
        paso  = info.volume_step
        lotes = round(round(lotes / paso) * paso, 2)
        lotes = max(info.volume_min, min(info.volume_max, lotes))
        return lotes
    except Exception as e:
        print(f"[Executor] Error calculando lotes: {e}")
        return info.volume_min


def _filling_mode(info):
    """Detecta el tipo de filling soportado por el simbolo."""
    if info.filling_mode & 4:
        return mt5.ORDER_FILLING_RETURN
    if info.filling_mode & 2:
        return mt5.ORDER_FILLING_IOC
    return mt5.ORDER_FILLING_FOK


# ---- POSICION ABIERTA (del bot, por simbolo) ----

def posicion_abierta(symbol):
    """Retorna la posicion abierta del bot en ese simbolo, o None."""
    try:
        poss = mt5.positions_get(symbol=symbol)
        if poss:
            for p in poss:
                if p.magic == MAGIC:
                    return p
    except Exception:
        pass
    return None


# ---- ABRIR ORDEN ----

def abrir_orden(senal):
    """Abre una orden en MT5 (compra/venta) con SL y TP2 del bot, en el simbolo
    que trae la senal. El bot mantiene UNA posicion por simbolo."""
    if not getattr(config, "AUTO_EJECUTAR", False):
        return False
    if not _conectar():
        return False
    try:
        symbol = senal.get("simbolo") or getattr(config, "SIMBOLO_MT5", "GOLD")
        riesgo = getattr(config, "RIESGO_USD_POR_TRADE", 100)

        # No abrir si ya hay posicion del bot EN ESE SIMBOLO
        if posicion_abierta(symbol):
            print(f"[Executor] Ya hay posicion del bot en {symbol} — se omite.")
            return False

        mt5.symbol_select(symbol, True)
        tick = mt5.symbol_info_tick(symbol)
        info = mt5.symbol_info(symbol)
        if tick is None or info is None:
            print(f"[Executor] No se pudo obtener datos de {symbol}.")
            return False

        direccion = senal["direccion"]
        sl  = senal["sl"]
        tp2 = senal["tp2"]

        if direccion == "compra":
            tipo   = mt5.ORDER_TYPE_BUY
            precio = tick.ask
        else:
            tipo   = mt5.ORDER_TYPE_SELL
            precio = tick.bid

        digits = info.digits
        precio = round(precio, digits)
        sl     = round(sl,     digits)
        tp2    = round(tp2,    digits)

        sl_dist = abs(precio - sl)
        lotes   = calcular_lotes(symbol, sl_dist, riesgo)

        request = {
            "action":       mt5.TRADE_ACTION_DEAL,
            "symbol":       symbol,
            "volume":       lotes,
            "type":         tipo,
            "price":        precio,
            "sl":           sl,
            "tp":           tp2,
            "deviation":    30,
            "magic":        MAGIC,
            "comment":      f"BOT {symbol} s={senal.get('score',0)}",
            "type_time":    mt5.ORDER_TIME_GTC,
            "type_filling": _filling_mode(info),
        }

        res = mt5.order_send(request)
        if res is None:
            print("[Executor] order_send devolvio None.")
            return False
        if res.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"[Executor] Error al abrir {symbol}: retcode={res.retcode} ({res.comment})")
            if res.retcode == 10030:  # filling no soportado -> reintentar RETURN
                request["type_filling"] = mt5.ORDER_FILLING_RETURN
                res = mt5.order_send(request)
                if res and res.retcode == mt5.TRADE_RETCODE_DONE:
                    print(f"[Executor] OK (RETURN) {symbol}: {direccion.upper()} {lotes}L @ {precio} SL={sl} TP={tp2} ticket={res.order}")
                    return True
            return False

        print(f"[Executor] OK {symbol}: {direccion.upper()} {lotes}L @ {precio} | SL={sl} TP2={tp2} | ticket={res.order}")
        return True

    except Exception as e:
        print(f"[Executor] Excepcion en abrir_orden: {e}")
        reset_mt5()
        return False
    finally:
        _desconectar()


# ---- MOVER SL A BREAKEVEN (por simbolo) ----

def mover_sl_be(symbol, entrada):
    """Mueve el stop de la posicion del bot en 'symbol' al precio de entrada (BE)."""
    if not _conectar():
        return False
    try:
        pos = posicion_abierta(symbol)
        if pos is None:
            return False
        info   = mt5.symbol_info(symbol)
        digits = info.digits if info else 5
        be     = round(entrada, digits)
        if abs(pos.sl - be) < pow(10, -digits):
            return False   # ya esta en BE

        res = mt5.order_send({
            "action":   mt5.TRADE_ACTION_SLTP,
            "symbol":   symbol,
            "position": pos.ticket,
            "sl":       be,
            "tp":       pos.tp,
        })
        if res and res.retcode == mt5.TRADE_RETCODE_DONE:
            print(f"[Executor] SL a BE ({be}) en {symbol} — ticket {pos.ticket}")
            return True
        code = res.retcode if res else "None"
        print(f"[Executor] Error moviendo SL a BE en {symbol}: retcode={code}")
        return False
    except Exception as e:
        print(f"[Executor] Excepcion en mover_sl_be: {e}")
        return False
    finally:
        _desconectar()


# ---- VIGILAR TP1 → MOVER BE (multi-par) ----

def vigilar_tp1(senales_pendientes):
    """Por cada senal pendiente: si su simbolo toco TP1 y sigue con posicion,
    mueve el SL a breakeven de ESE simbolo."""
    a_mover = []   # [(symbol, entrada), ...]
    if not _conectar():
        return
    try:
        for s in senales_pendientes:
            symbol = s.get("simbolo") or getattr(config, "SIMBOLO_MT5", "GOLD")
            if posicion_abierta(symbol) is None:
                continue
            if s.get("_tp1_tocado"):
                a_mover.append((symbol, s["entrada"]))
                continue
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                continue
            precio = float(tick.last or tick.bid)
            tp1 = s["tp1"]
            if (s["direccion"] == "venta"  and precio <= tp1) or \
               (s["direccion"] == "compra" and precio >= tp1):
                print(f"[Executor] TP1 tocado en {symbol} ({tp1}) — moviendo SL a BE...")
                a_mover.append((symbol, s["entrada"]))
    except Exception as e:
        print(f"[Executor] Error en vigilar_tp1: {e}")
    finally:
        _desconectar()

    # Mover a BE fuera del bloque de conexion (mover_sl_be reconecta solo)
    for symbol, entrada in a_mover:
        mover_sl_be(symbol, entrada)
