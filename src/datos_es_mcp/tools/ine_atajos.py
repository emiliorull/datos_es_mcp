"""Fast 1-step shortcuts for the most frequent official INE tables (EPA, IPC, PIB, IPV)."""

from typing import Any

from ..cache import CACHE
from ..http_client import fetch_json, format_http_error

INE_DATA_BASE = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA"
INE_TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={table_id}"

PERIOD_LABELS: dict[int, str] = {
    1: "Enero",
    2: "Febrero",
    3: "Marzo",
    4: "Abril",
    5: "Mayo",
    6: "Junio",
    7: "Julio",
    8: "Agosto",
    9: "Septiembre",
    10: "Octubre",
    11: "Noviembre",
    12: "Diciembre",
    19: "T1",
    20: "T2",
    21: "T3",
    22: "T4",
    28: "Anual",
}

INE_SHORTCUTS: dict[str, dict[str, str]] = {
    "epa_paro_edad": {
        "table_id": "65219",
        "titulo": "EPA — Tasas de paro por sexo y grupo de edad (Total Nacional)",
        "unidad": "%",
    },
    "epa_paro_ccaa": {
        "table_id": "65334",
        "titulo": "EPA — Tasas de paro por grupos de edad, sexo y Comunidad Autónoma",
        "unidad": "%",
    },
    "ipc_general": {
        "table_id": "76134",
        "titulo": "IPC — Tasas de variación del índice general nacional (mensual, anual y acumulada)",
        "unidad": "%",
    },
    "ipc_grupos": {
        "table_id": "76125",
        "titulo": "IPC — Índices y variaciones nacionales: general y grupos ECOICOP",
        "unidad": "Índice / %",
    },
    "pib_trimestral": {
        "table_id": "67821",
        "titulo": "CNTR — PIB a precios de mercado (trimestral, oferta)",
        "unidad": "Millones € / %",
    },
    "ipv_vivienda": {
        "table_id": "80270",
        "titulo": "IPV — Índice de Precios de Vivienda por CCAA (general, nueva y segunda mano, trimestral)",
        "unidad": "Índice / %",
    },
}


def format_ine_period(anyo: Any, fk_periodo: Any) -> str:
    """Convert INE Anyo + FK_Periodo into a clear Spanish period string (e.g. 'T3 2026', 'Noviembre 2026')."""
    if fk_periodo in PERIOD_LABELS:
        return f"{PERIOD_LABELS[int(fk_periodo)]} {anyo}"
    return f"{anyo} (periodo {fk_periodo})"


async def ine_indicador_rapido(
    indicador: str,
    filtro_texto: str = "",
    ultimos_periodos: int = 2,
    max_series: int = 25,
) -> dict[str, Any]:
    """Atajo oficial de 1 solo paso al INE para indicadores macro frecuentes.

    Valores admitidos de `indicador`:
    - 'epa_paro_edad': Tasa de paro por sexo y grupo de edad (16-19, 20-24, ..., 50-54, 55-59, 60-64, etc.)
    - 'epa_paro_ccaa': Tasa de paro por Comunidad Autónoma, sexo y grupo de edad
    - 'ipc_general': IPC nacional (variación mensual, anual y en lo que va de año)
    - 'ipc_grupos': IPC nacional por grupos ECOICOP (alimentos, vivienda, transporte...)
    - 'pib_trimestral': PIB trimestral de España (CNTR)
    - 'ipv_vivienda': Índice de Precios de Vivienda (general, nueva y segunda mano, nacional y por CCAA)
    """
    key = indicador.strip().lower()
    spec = INE_SHORTCUTS.get(key)
    if spec is None:
        return {
            "source": "INE (atajo rápido)",
            "error": f"Indicador '{indicador}' no reconocido.",
            "indicadores_disponibles": {k: v["titulo"] for k, v in INE_SHORTCUTS.items()},
        }

    nult = max(1, min(ultimos_periodos, 8))
    max_s = max(1, min(max_series, 60))
    table_id = spec["table_id"]
    cache_key = f"ine_fast:{table_id}:{nult}"

    try:
        raw_series = CACHE.get(cache_key)
        api_url = f"{INE_DATA_BASE}/{table_id}?nult={nult}"
        if raw_series is None:
            raw_series, api_url = await fetch_json(
                f"{INE_DATA_BASE}/{table_id}",
                params={"nult": nult},
                timeout=20.0,
            )
            CACHE.set(cache_key, raw_series, ttl_seconds=1800)

        # Support comma-separated filter keywords (e.g. "50,55,60" or "Ambos sexos,50")
        needles = [t.strip().lower() for t in filtro_texto.split(",") if t.strip()]
        rows = []
        for s in raw_series if isinstance(raw_series, list) else []:
            nombre = str(s.get("Nombre") or "").strip()
            low = nombre.lower()
            if needles and not any(n in low for n in needles):
                continue
            pts = []
            for p in (s.get("Data") or [])[:nult]:
                if p.get("Valor") is None:
                    continue
                pts.append(
                    {
                        "periodo": format_ine_period(p.get("Anyo"), p.get("FK_Periodo")),
                        "valor": p.get("Valor"),
                    }
                )
            if not pts:
                continue
            rows.append({"serie": nombre, "datos": pts})
            if len(rows) >= max_s:
                break

        return {
            "source": {
                "organismo": "Instituto Nacional de Estadística (INE)",
                "tabla_id": table_id,
                "titulo": spec["titulo"],
                "unidad_referencia": spec["unidad"],
                "url": INE_TABLE_URL.format(table_id=table_id),
                "api_url": api_url,
            },
            "filtro_aplicado": filtro_texto or None,
            "total_series_devueltas": len(rows),
            "series": rows,
        }
    except Exception as exc:
        return format_http_error(f"INE Tabla {table_id}", exc)
