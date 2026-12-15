"""Banco de España (BdE) statistical series API tools."""

from typing import Any

from ..cache import CACHE
from ..http_client import fetch_json, format_http_error

BDE_FAV_URL = "https://app.bde.es/bierest/resources/srdatosapp/favoritas"

KEY_BDE_SERIES: dict[str, str] = {
    "D_1NBAF472": "Euríbor a 1 año (media mensual, %)",
    "D_1NBAD472": "Euríbor a 1 año (diario, %)",
    "BE_11_1.1": "Deuda de las Administraciones Públicas según PDE (total, miles de euros)",
    "BE_11_1.10": "Deuda AAPP según PDE (% del PIB)",
    "D_1NBAM413": "Tipo de interés de las operaciones principales de financiación del BCE (%)",
    "D_1NBAM415": "Facilidad de depósito del BCE (%)",
    "BE_19_3.1": "Tipo de interés medio (TEDR) nuevos préstamos vivienda hogares (%)",
}


async def bde_series(series: str = "") -> dict[str, Any]:
    """Consulta el último dato oficial y metadatos de una o varias series del Banco de España.

    Pasa códigos separados por coma (ej. 'D_1NBAF472,BE_11_1.1') o déjalo vacío para consultar
    el panel de indicadores macro clave de España (Euríbor, Deuda PDE, tipos BCE, hipotecas).
    """
    codes = series.strip() or ",".join(KEY_BDE_SERIES.keys())
    cache_key = f"bde:fav:{codes}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        data, url = await fetch_json(
            BDE_FAV_URL,
            params={"idioma": "es", "series": codes},
        )
        rows = []
        for s in data if isinstance(data, list) else []:
            rows.append(
                {
                    "serie": s.get("serie"),
                    "descripcion": s.get("descripcionCorta") or s.get("descripcion"),
                    "valor": s.get("valor"),
                    "simbolo": s.get("simbolo"),
                    "fecha_valor": s.get("fechaValor"),
                    "frecuencia": s.get("codFrecuencia"),
                    "tendencia": s.get("tendencia"),
                }
            )
        result = {
            "source": {
                "organismo": "Banco de España (BdE)",
                "url": "https://www.bde.es/webbe/es/estadisticas/recursos/estadisticas-api.html",
                "api_url": url,
            },
            "catalogo_referencia": KEY_BDE_SERIES,
            "series": rows,
        }
        CACHE.set(cache_key, result, ttl_seconds=1800)
        return result
    except Exception as exc:
        return format_http_error("Banco de España (BdE)", exc)
