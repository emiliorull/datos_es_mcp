"""datos.gob.es National Open Data Catalog aggregator (SEPE, AEAT, IGAE, Interior/Criminalidad, OPI, CGPJ)."""

import csv
import io
import ipaddress
import json
import socket
from typing import Any
from urllib.parse import quote, urlparse

from ..cache import CACHE
from ..config import MAX_DOWNLOAD_BYTES
from ..http_client import fetch_json, fetch_text, format_http_error

DATOSGOB_BASE = "https://datos.gob.es/apidata/catalog"


def _pick_es(val: Any) -> str:
    """Extract Spanish string from datos.gob.es multilingual field."""
    if isinstance(val, str):
        return val
    if isinstance(val, dict):
        return str(val.get("_value") or val.get("es") or "")
    if isinstance(val, list):
        for item in val:
            if isinstance(item, dict) and item.get("_lang") == "es":
                return str(item.get("_value", ""))
        for item in val:
            if isinstance(item, dict) and "_value" in item:
                return str(item["_value"])
            if isinstance(item, str):
                return item
    return ""


async def datosgob_buscar(consulta: str, tamano: int = 10, pagina: int = 0) -> dict[str, Any]:
    """Busca datasets oficiales en el catálogo nacional datos.gob.es (SEPE, AEAT, IGAE, Interior, OPI, CGPJ, CCAA...)."""
    q = quote(consulta.strip(), safe="")
    if not q:
        return {"source": "datos.gob.es", "error": "Indica un término de búsqueda en 'consulta'."}
    cache_key = f"datosgob:{q}:{tamano}:{pagina}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        data, url = await fetch_json(
            f"{DATOSGOB_BASE}/dataset/title/{q}.json",
            params={"_pageSize": max(1, min(tamano, 20)), "_page": max(0, pagina)},
        )
        raw_items = (data.get("result") or {}).get("items") or []
        datasets = []
        for it in raw_items:
            dists = it.get("distribution") or []
            if isinstance(dists, dict):
                dists = [dists]
            recursos = []
            for d in dists[:6]:
                access = d.get("accessURL")
                fmt = d.get("format")
                fmt_val = (fmt.get("value") if isinstance(fmt, dict) else str(fmt or ""))
                if access:
                    recursos.append({"formato": fmt_val, "url": access})
            datasets.append(
                {
                    "titulo": _pick_es(it.get("title")),
                    "descripcion": _pick_es(it.get("description"))[:300],
                    "publicador": it.get("publisher"),
                    "modificado": it.get("modified"),
                    "url_catalogo": it.get("_about"),
                    "recursos": recursos,
                }
            )
        result = {
            "source": {
                "organismo": "datos.gob.es (Catálogo Nacional de Datos Abiertos)",
                "url": "https://datos.gob.es/es/catalogo",
                "api_url": url,
            },
            "total_devuelto": len(datasets),
            "datasets": datasets,
        }
        CACHE.set(cache_key, result, ttl_seconds=1800)
        return result
    except Exception as exc:
        return format_http_error("datos.gob.es", exc)


def _is_safe_public_url(url: str) -> tuple[bool, str]:
    """Block SSRF against loopback, private, link-local or Docker internal addresses."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, "Solo se permiten URLs públicas http/https."
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False, f"Acceso bloqueado a dirección no pública ({ip})."
    except socket.gaierror:
        return False, "No se pudo resolver el dominio de la URL."
    return True, ""


async def datosgob_leer_recurso(
    url: str,
    filtro_texto: str = "",
    max_filas: int = 40,
) -> dict[str, Any]:
    """Descarga y previsualiza de forma segura un recurso oficial CSV o JSON (hasta 2 MiB) para extraer cifras reales."""
    ok, reason = _is_safe_public_url(url)
    if not ok:
        return {"source": "datosgob_leer_recurso", "error": reason}
    max_filas = max(1, min(max_filas, 100))
    try:
        text, ctype, final_url = await fetch_text(
            url.strip(),
            headers={"Accept": "application/json, text/csv, text/plain;q=0.9, */*;q=0.5"},
            max_bytes=MAX_DOWNLOAD_BYTES,
        )
        needle = filtro_texto.strip().lower()

        if "json" in ctype.lower() or text.lstrip().startswith(("{", "[")):
            parsed = json.loads(text)
            if isinstance(parsed, list):
                rows = [r for r in parsed if not needle or needle in json.dumps(r, ensure_ascii=False).lower()]
                return {
                    "source": {"organismo": "Recurso oficial JSON", "url": final_url},
                    "formato": "json",
                    "total_coincidencias": len(rows),
                    "filas": rows[:max_filas],
                }
            return {
                "source": {"organismo": "Recurso oficial JSON", "url": final_url},
                "formato": "json",
                "resumen": json.dumps(parsed, ensure_ascii=False)[:8000],
            }

        # CSV parsing with delimiter sniffing (; vs , vs \t)
        sample = text[:4096]
        delim = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        matched: list[dict[str, Any]] = []
        total_seen = 0
        for row in reader:
            total_seen += 1
            if needle:
                blob = " ".join(str(v or "") for v in row.values()).lower()
                if needle not in blob:
                    continue
            matched.append(dict(row))
            if len(matched) >= max_filas:
                break
        return {
            "source": {"organismo": "Recurso oficial CSV", "url": final_url},
            "formato": "csv",
            "delimitador": delim,
            "columnas": reader.fieldnames or [],
            "filas_leidas": total_seen,
            "filas": matched,
        }
    except Exception as exc:
        return format_http_error("Recurso de datos abiertos", exc)
