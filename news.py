# ============================================================
#  Noticias economicas (filtro de riesgo)
#  Usa el calendario semanal gratuito de ForexFactory (JSON).
#  Sirve como FILTRO: si hay noticia de alto impacto USD cerca,
#  baja la puntuacion (mejor no operar en ese momento).
# ============================================================
from datetime import datetime, timezone

try:
    import requests
except ImportError:
    requests = None

import config

URL_CALENDARIO = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


def analizar_noticias(ventana_horas=None, monedas=None):
    ventana_horas = ventana_horas or config.NOTICIAS_VENTANA_HORAS
    monedas = monedas or config.NOTICIAS_MONEDAS

    res = {"disponible": False, "riesgo": "desconocido",
           "eventos_proximos": [], "detalle": ""}

    if requests is None:
        res["detalle"] = "Falta la libreria 'requests' (pip install requests)."
        return res

    try:
        r = requests.get(URL_CALENDARIO, timeout=10,
                         headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        eventos = r.json()
    except Exception as e:
        res["detalle"] = f"No se pudo leer el calendario economico ({e})."
        return res

    ahora = datetime.now(timezone.utc)
    proximos = []
    for ev in eventos:
        if ev.get("country") not in monedas:
            continue
        if str(ev.get("impact", "")).lower() != "high":
            continue
        fecha_str = ev.get("date")
        if not fecha_str:
            continue
        try:
            fecha = datetime.fromisoformat(str(fecha_str).replace("Z", "+00:00"))
        except Exception:
            continue
        horas = abs((fecha - ahora).total_seconds()) / 3600.0
        if horas <= ventana_horas:
            proximos.append({"titulo": ev.get("title"), "fecha": fecha_str})

    res["disponible"] = True
    res["eventos_proximos"] = proximos
    if proximos:
        titulos = ", ".join(p["titulo"] for p in proximos[:3])
        res["riesgo"] = "alto"
        res["detalle"] = (f"{len(proximos)} noticia(s) de alto impacto USD en "
                          f"+/-{ventana_horas:g}h: {titulos}. Mejor esperar.")
    else:
        res["riesgo"] = "bajo"
        res["detalle"] = "Sin noticias de alto impacto USD inminentes."

    return res
