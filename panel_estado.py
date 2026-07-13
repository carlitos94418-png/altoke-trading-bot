# ============================================================
#  ESTADO COMPARTIDO DEL PANEL
#  El bot (hilo principal) LLENA el snapshot con datos del MT5.
#  El panel web (hilos HTTP) lo LEE. Asi NO se abre una 2a
#  conexion al puente (que solo admite una).
# ============================================================
import threading

_LOCK = threading.Lock()
_SNAP = {
    "conectado": False, "cuenta": "—", "broker": "—",
    "balance": 0.0, "equity": 0.0, "profit": 0.0, "drawdown_pct": 0.0,
    "posiciones": [], "historial": [], "ts": 0,
}


def set_snapshot(d):
    with _LOCK:
        _SNAP.update(d)


def get_snapshot():
    with _LOCK:
        return dict(_SNAP)
