"""Energy (REData / Red Eléctrica de España) and Climate (AEMET OpenData) tools + AEMET key monitor."""

import base64
from datetime import datetime, timezone
import json
from typing import Any

from ..cache import CACHE
from ..config import AEMET_API_KEY, AEMET_EXPIRY_WARN_DAYS
from ..http_client import fetch_json, format_http_error

REE_BASE = "https://apidatos.ree.es/es/datos"
AEMET_BASE = "https://opendata.aemet.es/opendata/api"


async def ree_datos(
    categoria: str,
    widget: str,
    fecha_inicio: str,
    fecha_fin: str,
    truncado: str = "month",
) -> dict[str, Any]:
    """Consulta REData de Red Eléctrica de España (sin API key).

    Ejemplos:
    - categoria='generacion', widget='estructura-generacion' (mix eléctrico: solar, eólica, nuclear, gas...)
    - categoria='demanda', widget='evolucion'
    - categoria='mercados', widget='precios-mercados-tiempo-real'
    - categoria='intercambios', widget='todas-fronteras-fisicos'
    Fechas en formato ISO: '2026-01-01T00:00' y '2026-12-01T23:59'. truncado: 'hour'|'day'|'month'|'year'.
    """
    cache_key = f"ree:{categoria}:{widget}:{fecha_inicio}:{fecha_fin}:{truncado}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        data, url = await fetch_json(
            f"{REE_BASE}/{categoria.strip()}/{widget.strip()}",
            params={
                "start_date": fecha_inicio.strip(),
                "end_date": fecha_fin.strip(),
                "time_trunc": truncado.strip(),
            },
        )
        included = []
        for serie in data.get("included", []):
            attrs = serie.get("attributes") or {}
            vals = attrs.get("values") or []
            included.append(
                {
                    "tecnologia_o_serie": attrs.get("title") or serie.get("id"),
                    "tipo": attrs.get("type"),
                    "total_puntos": len(vals),
                    "valores": vals[:60],
                }
            )
        result = {
            "source": {
                "organismo": "Red Eléctrica de España (REData)",
                "titulo": (data.get("data") or {}).get("attributes", {}).get("title"),
                "url": "https://www.ree.es/es/datos/apidatos",
                "api_url": url,
            },
            "series": included,
        }
        CACHE.set(cache_key, result, ttl_seconds=900)
        return result
    except Exception as exc:
        return format_http_error("REData (Red Eléctrica)", exc)


def decode_aemet_jwt_expiry(token: str) -> dict[str, Any]:
    """Decode JWT payload (without verification) to read AEMET key expiration date."""
    parts = token.split(".")
    if len(parts) < 2:
        return {"valid_jwt": False}
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
    except Exception:
        return {"valid_jwt": False}
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)):
        return {"valid_jwt": True, "exp": None}
    exp_dt = datetime.fromtimestamp(exp, tz=timezone.utc)
    now = datetime.now(tz=timezone.utc)
    days_remaining = round((exp_dt - now).total_seconds() / 86400, 1)
    return {
        "valid_jwt": True,
        "expires_at_utc": exp_dt.isoformat(),
        "days_remaining": days_remaining,
        "expired": days_remaining <= 0,
    }


async def check_aemet_key_status(live_check: bool = True) -> dict[str, Any]:
    """Comprueba la vigencia (JWT exp) y validez en vivo de la clave de AEMET OpenData."""
    if not AEMET_API_KEY:
        return {
            "status": "missing",
            "needs_alert": True,
            "message": "AEMET_API_KEY no está configurada.",
            "renewal_url": "https://opendata.aemet.es/centrodedescargas/obtencionAPIKey",
        }

    jwt_info = decode_aemet_jwt_expiry(AEMET_API_KEY)
    live_ok = None
    live_status_code = None
    live_detail = None

    if live_check:
        try:
            meta, _ = await fetch_json(
                f"{AEMET_BASE}/valores/climatologicos/inventarioestaciones/todasestaciones",
                headers={"api_key": AEMET_API_KEY},
                timeout=15.0,
            )
            live_status_code = meta.get("estado")
            live_ok = live_status_code == 200
            live_detail = meta.get("descripcion")
        except Exception as exc:
            live_ok = False
            live_detail = f"{type(exc).__name__}: {exc}"

    days_rem = jwt_info.get("days_remaining")
    if live_ok is False:
        status = "error"
        needs_alert = True
        msg = f"La API de AEMET falló la comprobación en vivo ({live_detail})."
    elif jwt_info.get("expired"):
        status = "expired"
        needs_alert = True
        msg = f"La clave de AEMET caducó el {jwt_info.get('expires_at_utc')}."
    elif days_rem is not None and days_rem <= AEMET_EXPIRY_WARN_DAYS:
        status = "warning"
        needs_alert = True
        msg = f"La clave de AEMET caduca en {days_rem} días ({jwt_info.get('expires_at_utc')}). Conviene renovarla."
    else:
        status = "ok"
        needs_alert = False
        msg = f"Clave AEMET operativa ({days_rem} días restantes hasta {jwt_info.get('expires_at_utc')})."

    return {
        "status": status,
        "needs_alert": needs_alert,
        "message": msg,
        "live_ok": live_ok,
        "live_status_code": live_status_code,
        "live_detail": live_detail,
        **jwt_info,
        "renewal_url": "https://opendata.aemet.es/centrodedescargas/obtencionAPIKey",
    }


async def _aemet_two_step(path: str) -> tuple[Any, str]:
    """Execute AEMET OpenData 2-step API call (metadata -> signed data URL)."""
    if not AEMET_API_KEY:
        raise ValueError("AEMET_API_KEY no configurada en .env")
    meta, meta_url = await fetch_json(f"{AEMET_BASE}{path}", headers={"api_key": AEMET_API_KEY})
    if meta.get("estado") != 200 or not meta.get("datos"):
        raise RuntimeError(f"AEMET estado={meta.get('estado')}: {meta.get('descripcion')}")
    data, _ = await fetch_json(meta["datos"], encoding="iso-8859-15")
    return data, meta_url


async def aemet_estaciones(filtro: str = "", max_resultados: int = 25) -> dict[str, Any]:
    """Lista y filtra estaciones climatológicas de AEMET por provincia o nombre (devuelve el 'indicativo')."""
    try:
        estaciones = CACHE.get("aemet:estaciones")
        if estaciones is None:
            estaciones, _ = await _aemet_two_step("/valores/climatologicos/inventarioestaciones/todasestaciones")
            CACHE.set("aemet:estaciones", estaciones, ttl_seconds=86400)
        needle = filtro.strip().lower()
        matches = []
        for e in estaciones:
            blob = f"{e.get('indicativo','')} {e.get('nombre','')} {e.get('provincia','')}".lower()
            if needle and needle not in blob:
                continue
            matches.append(
                {
                    "indicativo": e.get("indicativo"),
                    "nombre": e.get("nombre"),
                    "provincia": e.get("provincia"),
                    "altitud": e.get("altitud"),
                }
            )
            if len(matches) >= max(1, min(max_resultados, 50)):
                break
        return {
            "source": {
                "organismo": "AEMET OpenData",
                "url": "https://opendata.aemet.es/",
            },
            "total_devuelto": len(matches),
            "estaciones": matches,
        }
    except Exception as exc:
        return format_http_error("AEMET Estaciones", exc)


async def aemet_climatologia(
    indicativo: str,
    fecha_inicio: str,
    fecha_fin: str,
) -> dict[str, Any]:
    """Consulta valores climatológicos diarios de una estación AEMET (fechas YYYY-MM-DD, ej. '2026-07-01')."""
    path = (
        f"/valores/climatologicos/diarios/datos/"
        f"fechaini/{fecha_inicio.strip()}T00:00:00UTC/"
        f"fechafin/{fecha_fin.strip()}T23:59:59UTC/"
        f"estacion/{indicativo.strip()}"
    )
    cache_key = f"aemet:clim:{path}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        rows, api_url = await _aemet_two_step(path)
        compact = [
            {
                "fecha": r.get("fecha"),
                "nombre": r.get("nombre"),
                "provincia": r.get("provincia"),
                "tmed": r.get("tmed"),
                "tmin": r.get("tmin"),
                "tmax": r.get("tmax"),
                "prec": r.get("prec"),
                "velmedia": r.get("velmedia"),
                "racha": r.get("racha"),
            }
            for r in (rows if isinstance(rows, list) else [])[:120]
        ]
        result = {
            "source": {
                "organismo": "AEMET OpenData",
                "indicativo": indicativo.strip(),
                "url": "https://opendata.aemet.es/",
                "api_url": api_url,
            },
            "total_dias": len(compact),
            "datos": compact,
        }
        CACHE.set(cache_key, result, ttl_seconds=3600)
        return result
    except Exception as exc:
        return format_http_error(f"AEMET Climatología ({indicativo})", exc)
