"""World Bank and OECD SDMX REST API tools for international comparisons."""

from typing import Any

from ..cache import CACHE
from ..http_client import fetch_json, format_http_error


async def worldbank_indicador(
    indicador: str,
    paises: str = "ESP;EUU;DEU;FRA;ITA;PRT",
    anios: str = "2015:2025",
) -> dict[str, Any]:
    """Consulta un indicador del Banco Mundial (ej. 'NY.GDP.MKTP.KD.ZG', 'SH.XPD.CHEX.GD.ZS', 'SI.POV.GINI')."""
    ind = indicador.strip()
    ctry = paises.strip()
    cache_key = f"wb:{ctry}:{ind}:{anios}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        data, url = await fetch_json(
            f"https://api.worldbank.org/v2/country/{ctry}/indicator/{ind}",
            params={"format": "json", "date": anios.strip(), "per_page": 250},
        )
        if not isinstance(data, list) or len(data) < 2 or data[1] is None:
            return {
                "source": {"organismo": "Banco Mundial", "url": url},
                "error": "No se encontraron datos para ese indicador/país/periodo.",
            }
        rows = [
            {
                "pais": (r.get("country") or {}).get("value"),
                "codigo_pais": r.get("countryiso3code"),
                "anio": r.get("date"),
                "valor": r.get("value"),
            }
            for r in data[1]
            if r.get("value") is not None
        ]
        ind_name = (data[1][0].get("indicator") or {}).get("value") if data[1] else ind
        result = {
            "source": {
                "organismo": "Banco Mundial (World Bank Open Data)",
                "indicador": ind,
                "nombre": ind_name,
                "url": f"https://data.worldbank.org/indicator/{ind}?locations=ES",
                "api_url": url,
            },
            "total_filas": len(rows),
            "datos": rows,
        }
        CACHE.set(cache_key, result, ttl_seconds=3600)
        return result
    except Exception as exc:
        return format_http_error(f"Banco Mundial ({ind})", exc)


async def oecd_consultar(
    dataflow: str,
    key: str = "all",
    desde: str = "2020",
    agencia: str = "OECD.SDD.STES",
    max_filas: int = 60,
) -> dict[str, Any]:
    """Consulta datasets de la OCDE mediante su API SDMX REST (ej. dataflow='DSD_STES@DF_CLI', agencia='OECD.SDD.STES')."""
    url_base = f"https://sdmx.oecd.org/public/rest/data/{agencia.strip()},{dataflow.strip()}/{key.strip()}"
    cache_key = f"oecd:{url_base}:{desde}:{max_filas}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        payload, url = await fetch_json(
            url_base,
            params={
                "startPeriod": desde.strip(),
                "dimensionAtObservation": "AllDimensions",
                "format": "jsondata",
            },
            headers={"Accept": "application/vnd.sdmx.data+json;version=2.0"},
            timeout=30.0,
        )
        data_obj = payload.get("data", payload)
        structures = data_obj.get("structures") or []
        dims = (structures[0].get("dimensions", {}).get("observation", [])) if structures else []
        datasets = data_obj.get("dataSets") or []
        observations = datasets[0].get("observations", {}) if datasets else {}

        rows = []
        for obs_key, obs_val in observations.items():
            indices = [int(i) for i in obs_key.split(":")]
            row: dict[str, Any] = {}
            for pos, idx in enumerate(indices):
                if pos < len(dims):
                    d = dims[pos]
                    vals = d.get("values", [])
                    v_obj = vals[idx] if idx < len(vals) else {}
                    row[d.get("id", f"dim_{pos}")] = v_obj.get("id") or v_obj.get("name")
            row["value"] = obs_val[0] if isinstance(obs_val, list) and obs_val else obs_val
            rows.append(row)
            if len(rows) >= max(1, min(max_filas, 150)):
                break

        result = {
            "source": {
                "organismo": "OCDE (OECD Data Explorer / SDMX)",
                "agencia": agencia,
                "dataflow": dataflow,
                "url": "https://data-explorer.oecd.org/",
                "api_url": url,
            },
            "total_filas": len(rows),
            "datos": rows,
        }
        CACHE.set(cache_key, result, ttl_seconds=3600)
        return result
    except Exception as exc:
        return format_http_error(f"OCDE ({agencia},{dataflow})", exc)
