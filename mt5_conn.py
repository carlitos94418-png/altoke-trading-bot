# ============================================================
#  CONEXION A METATRADER 5 (nativa o via puente mt5linux)
#  ------------------------------------------------------------
#  - Windows/laptop:  usa la libreria nativa "MetaTrader5".
#  - Linux/VPS:       si config.MT5_BRIDGE_HOST esta definido, usa el
#                     puente "mt5linux" contra el contenedor Docker
#                     gmag11/metatrader5_vnc (RPyC en el puerto 8001).
#
#  Todo el resto del bot (executor, data_feed_mt5, tracker) obtiene el
#  objeto MT5 desde aqui con get_mt5(), sin saber cual de los dos es.
# ============================================================
import config

_mt5 = None          # objeto cacheado (modulo nativo o cliente del puente)


def _host_puente():
    return str(getattr(config, "MT5_BRIDGE_HOST", "") or "").strip()


def _crear():
    """Crea el objeto MT5 segun el entorno. Lanza excepcion si no se puede."""
    host = _host_puente()
    if host:
        # --- Puente mt5linux (Linux/VPS -> contenedor MT5) ---
        from mt5linux import MetaTrader5
        port = int(getattr(config, "MT5_BRIDGE_PORT", 8001) or 8001)
        return MetaTrader5(host=host, port=port)
    # --- Nativo (Windows/laptop) ---
    import MetaTrader5 as mt5
    return mt5


_aviso_fallo = [0.0]   # para no spamear el log de errores


def get_mt5():
    """Devuelve el objeto MT5 conectado (nativo o puente), o None si falla.

    Cachea el resultado. Si aun no se logro (ej. el contenedor arrancando o el
    puente caido), reintenta en la SIGUIENTE llamada -> el bot se auto-reconecta.
    """
    global _mt5
    if _mt5 is not None:
        return _mt5
    try:
        _mt5 = _crear()
        if _mt5 is not None:
            print("[mt5_conn] Conectado a MT5 (puente/nativo).")
    except Exception as e:
        # Avisar como mucho 1 vez por minuto (evita miles de lineas iguales)
        import time as _t
        if _t.time() - _aviso_fallo[0] > 60:
            print(f"[mt5_conn] Sin conexion a MT5 (reintentando): {e}")
            _aviso_fallo[0] = _t.time()
        _mt5 = None
    return _mt5


def reset_mt5():
    """Descarta la conexion actual para forzar una reconexion limpia en el
    proximo get_mt5(). Se llama cuando una operacion con MT5 falla (puente
    reiniciado, sesion caida, etc.) -> BLINDAJE / auto-reconexion."""
    global _mt5
    try:
        if _mt5 is not None and _host_puente():
            # cerrar la conexion RPyC vieja del puente si es posible
            try:
                _mt5.shutdown()
            except Exception:
                pass
    except Exception:
        pass
    _mt5 = None


def mt5_disponible():
    """True si existe alguna via para usar MT5 (nativa o puente configurado)."""
    if _host_puente():
        try:
            import mt5linux  # noqa: F401
            return True
        except ImportError:
            return False
    try:
        import MetaTrader5  # noqa: F401
        return True
    except ImportError:
        return False
