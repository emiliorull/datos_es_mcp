"""BOE (Boletín Oficial del Estado) Open Data API tools."""

import json
import re
from typing import Any
import xml.etree.ElementTree as ET

from ..cache import CACHE
from ..http_client import fetch_json, fetch_text, format_http_error

BOE_BASE = "https://www.boe.es/datosabiertos/api"


async def boe_buscar_legislacion(
    query: str = "",
    limit: int = 10,
    offset: int = 0,
) -> dict[str, Any]:
    """Busca normas en la API de Legislación Consolidada del BOE por título/texto."""
    limit = max(1, min(limit, 30))
    params: dict[str, Any] = {"limit": limit, "offset": max(0, offset)}
    if query.strip():
        q_clean = query.strip().replace('"', "")
        params["query"] = json.dumps({"query": {"query_string": {"query": f"titulo:({q_clean})"}}})
    try:
        data, url = await fetch_json(
            f"{BOE_BASE}/legislacion-consolidada",
            params=params,
            headers={"Accept": "application/json"},
        )
        items = data.get("data", []) if isinstance(data, dict) else []
        results = []
        for it in items[:limit]:
            norm_id = it.get("identificador")
            results.append(
                {
                    "identificador": norm_id,
                    "titulo": it.get("titulo"),
                    "rango": (it.get("rango") or {}).get("texto") if isinstance(it.get("rango"), dict) else it.get("rango"),
                    "departamento": (it.get("departamento") or {}).get("texto")
                    if isinstance(it.get("departamento"), dict)
                    else it.get("departamento"),
                    "fecha_publicacion": it.get("fecha_publicacion"),
                    "vigencia_agotada": it.get("vigencia_agotada"),
                    "estado_consolidacion": (it.get("estado_consolidacion") or {}).get("texto")
                    if isinstance(it.get("estado_consolidacion"), dict)
                    else it.get("estado_consolidacion"),
                    "url_html": it.get("url_html_consolidada")
                    or (f"https://www.boe.es/buscar/act.php?id={norm_id}" if norm_id else None),
                }
            )
        return {
            "source": {"organismo": "Boletín Oficial del Estado (BOE)", "url": url},
            "total_devuelto": len(results),
            "normas": results,
        }
    except Exception as exc:
        return format_http_error("BOE Legislación Consolidada", exc)


async def boe_obtener_ley(
    identificador: str,
    incluir_texto: bool = True,
    filtro_articulo: str = "",
    max_caracteres: int = 12000,
) -> dict[str, Any]:
    """Obtiene metadatos y texto consolidado vigente de una norma del BOE (ej. 'BOE-A-2015-10566')."""
    norm_id = identificador.strip().upper()
    cache_key = f"boe:ley:{norm_id}:{incluir_texto}:{filtro_articulo}:{max_caracteres}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        meta_resp, meta_url = await fetch_json(
            f"{BOE_BASE}/legislacion-consolidada/id/{norm_id}",
            headers={"Accept": "application/json"},
        )
        meta = (meta_resp.get("data") or {}).get("metadatos", {}) if isinstance(meta_resp, dict) else {}
        result: dict[str, Any] = {
            "source": {
                "organismo": "Boletín Oficial del Estado (BOE)",
                "identificador": norm_id,
                "url": f"https://www.boe.es/buscar/act.php?id={norm_id}",
                "api_url": meta_url,
            },
            "metadatos": {
                "titulo": meta.get("titulo"),
                "rango": (meta.get("rango") or {}).get("texto") if isinstance(meta.get("rango"), dict) else meta.get("rango"),
                "fecha_publicacion": meta.get("fecha_publicacion"),
                "fecha_vigencia": meta.get("fecha_vigencia"),
                "vigencia_agotada": meta.get("vigencia_agotada"),
                "estatus_derogacion": meta.get("estatus_derogacion"),
                "estado_consolidacion": (meta.get("estado_consolidacion") or {}).get("texto")
                if isinstance(meta.get("estado_consolidacion"), dict)
                else meta.get("estado_consolidacion"),
            },
        }
        if incluir_texto:
            raw_xml, _, _ = await fetch_text(
                f"{BOE_BASE}/legislacion-consolidada/id/{norm_id}/texto",
                headers={"Accept": "application/xml"},
                max_bytes=1_500_000,
            )
            bloques: list[str] = []
            try:
                root = ET.fromstring(raw_xml)
                needle = filtro_articulo.strip().lower()
                for bloque in root.findall(".//bloque"):
                    titulo_b = bloque.attrib.get("titulo", "")
                    texto_b = " ".join(t.strip() for t in bloque.itertext() if t and t.strip())
                    if needle and needle not in titulo_b.lower() and needle not in texto_b.lower():
                        continue
                    bloques.append(f"[{titulo_b}] {texto_b}" if titulo_b else texto_b)
                texto_final = "\n\n".join(bloques)
            except ET.ParseError:
                texto_final = re.sub(r"<[^>]+>", " ", raw_xml)
                texto_final = re.sub(r"\s+", " ", texto_final).strip()
            cap = max(500, min(max_caracteres, 25000))
            result["texto_truncado"] = len(texto_final) > cap
            result["texto"] = texto_final[:cap]
        CACHE.set(cache_key, result, ttl_seconds=1800)
        return result
    except Exception as exc:
        return format_http_error(f"BOE ({norm_id})", exc)


async def boe_sumario(fecha_yyyymmdd: str, max_disposiciones: int = 40) -> dict[str, Any]:
    """Obtiene el sumario oficial del BOE para una fecha concreta en formato YYYYMMDD (ej. '20261214')."""
    fecha = re.sub(r"\D", "", fecha_yyyymmdd)
    if len(fecha) != 8:
        return {"source": "BOE", "error": "La fecha debe tener formato YYYYMMDD (ej. 20261214)."}
    try:
        data, url = await fetch_json(
            f"{BOE_BASE}/boe/sumario/{fecha}",
            headers={"Accept": "application/json"},
        )
        diario = (((data.get("data") or {}).get("sumario") or {}).get("diario") or [])
        if isinstance(diario, dict):
            diario = [diario]
        disposiciones: list[dict[str, Any]] = []
        for d in diario:
            secciones = d.get("seccion", [])
            if isinstance(secciones, dict):
                secciones = [secciones]
            for sec in secciones:
                sec_name = sec.get("nombre")
                deptos = sec.get("departamento", [])
                if isinstance(deptos, dict):
                    deptos = [deptos]
                for dep in deptos:
                    dep_name = dep.get("nombre")
                    epigrafes = dep.get("epigrafe", [])
                    if isinstance(epigrafes, dict):
                        epigrafes = [epigrafes]
                    for epi in epigrafes:
                        items = epi.get("item", [])
                        if isinstance(items, dict):
                            items = [items]
                        for it in items:
                            if len(disposiciones) >= max_disposiciones:
                                break
                            disposiciones.append(
                                {
                                    "identificador": it.get("identificador"),
                                    "seccion": sec_name,
                                    "departamento": dep_name,
                                    "titulo": it.get("titulo"),
                                    "url_html": it.get("url_html"),
                                    "url_pdf": (it.get("url_pdf") or {}).get("texto")
                                    if isinstance(it.get("url_pdf"), dict)
                                    else it.get("url_pdf"),
                                }
                            )
        return {
            "source": {
                "organismo": "Boletín Oficial del Estado (BOE)",
                "fecha": fecha,
                "url": f"https://www.boe.es/boe/dias/{fecha[:4]}/{fecha[4:6]}/{fecha[6:8]}/",
                "api_url": url,
            },
            "total_devuelto": len(disposiciones),
            "disposiciones": disposiciones,
        }
    except Exception as exc:
        return format_http_error(f"BOE Sumario ({fecha})", exc)
