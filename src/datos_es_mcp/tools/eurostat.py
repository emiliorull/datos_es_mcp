"""Eurostat official Dissemination REST API (JSON-stat 2.0) tool."""

import itertools
from typing import Any

from ..cache import CACHE
from ..http_client import fetch_json, format_http_error

EUROSTAT_BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"


def flatten_jsonstat(payload: dict[str, Any], max_rows: int = 80) -> list[dict[str, Any]]:
    """Flatten a JSON-stat 2.0 response into readable observation dictionaries."""
    dim_ids: list[str] = payload.get("id", [])
    sizes: list[int] = payload.get("size", [])
    dimensions: dict[str, Any] = payload.get("dimension", {})
    values: dict[str, Any] | list[Any] = payload.get("value", {})

    if not dim_ids or not sizes:
        return []

    dim_keys_labels: list[list[tuple[str, str]]] = []
    for dim_id in dim_ids:
        cat = (dimensions.get(dim_id) or {}).get("category") or {}
        idx_map = cat.get("index") or {}
        lbl_map = cat.get("label") or {}
        if isinstance(idx_map, dict):
            ordered = sorted(idx_map.items(), key=lambda kv: kv[1])
            codes = [k for k, _ in ordered]
        elif isinstance(idx_map, list):
            codes = idx_map
        else:
            codes = list(lbl_map.keys())
        dim_keys_labels.append([(c, lbl_map.get(c, c)) for c in codes])

    rows: list[dict[str, Any]] = []
    for flat_idx, combo in enumerate(itertools.product(*dim_keys_labels)):
        if isinstance(values, dict):
            val = values.get(str(flat_idx))
        elif isinstance(values, list) and flat_idx < len(values):
            val = values[flat_idx]
        else:
            val = None
        if val is None:
            continue
        row: dict[str, Any] = {}
        for dim_id, (code, label) in zip(dim_ids, combo):
            row[dim_id] = code if dim_id in ("geo", "time") else f"{code} ({label})"
            if dim_id == "geo" and label != code:
                row["geo_label"] = label
        row["value"] = val
        rows.append(row)
        if len(rows) >= max_rows:
            break
    return rows


async def eurostat_consultar(
    dataset: str,
    geos: str = "ES,EU27_2020,DE,FR,IT,PT",
    filtros: str = "",
    desde: str = "2020",
    max_filas: int = 80,
) -> dict[str, Any]:
    """Consulta un dataset oficial de Eurostat en JSON-stat 2.0 para comparar España con la UE.

    Ejemplos de dataset:
    - 'prc_hicp_manr' (inflación armonizada HICP mensual interanual; filtros='coicop=CP00')
    - 'gov_10dd_edpt1' (déficit y deuda pública % PIB; filtros='unit=PC_GDP&sector=S13&na_item=GD')
    - 'une_rt_m' (tasa de paro mensual; filtros='sex=T&age=TOTAL&s_adj=SA&unit=PC_ACT')
    - 'gov_10a_taxag' (presión fiscal / impuestos % PIB; filtros='unit=PC_GDP&sector=S13&na_item=D2_D5_D91_D61_M_D995')
    - 'nama_10_pc' (PIB per cápita)
    """
    ds = dataset.strip()
    params_list: list[tuple[str, str]] = [("lang", "EN")]
    if desde.strip():
        params_list.append(("sinceTimePeriod", desde.strip()))
    for g in [x.strip() for x in geos.split(",") if x.strip()]:
        params_list.append(("geo", g))
    if filtros.strip():
        for pair in filtros.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                for item in v.split(","):
                    if item.strip():
                        params_list.append((k.strip(), item.strip()))

    cache_key = f"eurostat:{ds}:{params_list}:{max_filas}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        import httpx
        from ..config import HTTP_TIMEOUT
        from ..http_client import DEFAULT_HEADERS

        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
            resp = await client.get(f"{EUROSTAT_BASE}/{ds}", params=params_list, headers=DEFAULT_HEADERS)
            resp.raise_for_status()
            payload = resp.json()
            final_url = str(resp.url)

        rows = flatten_jsonstat(payload, max_rows=max(1, min(max_filas, 200)))
        result = {
            "source": {
                "organismo": "Eurostat (Comisión Europea)",
                "dataset": ds,
                "label": payload.get("label"),
                "updated": payload.get("updated"),
                "url": f"https://ec.europa.eu/eurostat/databrowser/view/{ds}/default/table?lang=en",
                "api_url": final_url,
            },
            "total_filas": len(rows),
            "datos": rows,
        }
        CACHE.set(cache_key, result, ttl_seconds=1800)
        return result
    except Exception as exc:
        return format_http_error(f"Eurostat ({ds})", exc)
