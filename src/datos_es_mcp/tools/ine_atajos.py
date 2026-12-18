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

INE_SHORTCUTS: dict[str, dict[str, Any]] = {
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
    "poblacion_extranjera": {
        "table_id": "59585",
        "titulo": "ECP — Población residente en España por nacionalidad (Total / Española / Extranjera), sexo y edad",
        "unidad": "Personas",
    },
    "poblacion_provincias": {
        "table_id": "56950",
        "titulo": "ECP — Población residente por provincia y sexo (52 provincias + Total Nacional)",
        "unidad": "Personas",
    },
    "migraciones_flujos": {
        "table_id": "59011",
        "titulo": "ECP — Flujos trimestrales de inmigración procedente del extranjero por nacionalidad",
        "unidad": "Personas",
    },
    "saldo_migratorio": {
        "table_id": "69758",
        "titulo": "EMCR — Saldo migratorio exterior anual (inmigraciones menos emigraciones)",
        "unidad": "Personas",
    },
    "suicidios_provincias": {
        "table_id": "9936",
        "titulo": "Defunciones por suicidio y lesiones autoinfligidas por provincia y sexo (52 provincias + Total)",
        "unidad": "Personas",
        "tv": ["577:291398"],
    },
}


def format_ine_period(anyo: Any, fk_periodo: Any) -> str:
    """Convert INE Anyo + FK_Periodo into a clear Spanish period string (e.g. 'T3 2026', 'Noviembre 2026')."""
    if fk_periodo in PERIOD_LABELS:
        return f"{PERIOD_LABELS[int(fk_periodo)]} {anyo}"
    return f"{anyo} (periodo {fk_periodo})"


def matches_series_filter(series_name: str, filtro_texto: str) -> bool:
    """Match series name with comma-separated OR clauses and space-separated AND tokens.

    Examples:
    - '50,55,60' -> matches '50' OR '55' OR '60'
    - 'Nacional General, Nacional Nueva' -> matches ('Nacional' AND 'General') OR ('Nacional' AND 'Nueva')
    """
    clauses = [c.strip().lower() for c in filtro_texto.split(",") if c.strip()]
    if not clauses:
        return True
    low = series_name.lower()
    for clause in clauses:
        tokens = [tok for tok in clause.split() if tok]
        if tokens and all(tok in low for tok in tokens):
            return True
    return False


async def ine_indicador_rapido(
    indicador: str,
    filtro_texto: str = "",
    ultimos_periodos: int = 2,
    max_series: int = 60,
) -> dict[str, Any]:
    """Atajo oficial de 1 solo paso al INE para indicadores macro y provinciales (hasta 80 periodos históricos).

    Valores admitidos de `indicador`:
    - 'epa_paro_edad': Tasa de paro por sexo y grupo de edad (16-19, ..., 50-54, 55-59, 60-64, etc.)
    - 'epa_paro_ccaa': Tasa de paro por Comunidad Autónoma, sexo y grupo de edad
    - 'ipc_general': IPC nacional (variación mensual, anual y en lo que va de año)
    - 'ipc_grupos': IPC nacional por grupos ECOICOP (alimentos, vivienda, transporte...)
    - 'pib_trimestral': PIB trimestral de España (CNTR)
    - 'ipv_vivienda': Índice de Precios de Vivienda (general, nueva y segunda mano, nacional y por CCAA)
    - 'poblacion_extranjera': Población residente total, española y extranjera en España (ECP)
    - 'poblacion_provincias': Población residente por provincia y sexo (52 provincias + Total, ECP)
    - 'migraciones_flujos': Flujos trimestrales de inmigraciones procedentes del extranjero por nacionalidad (ECP)
    - 'saldo_migratorio': Saldo migratorio exterior anual (EMCR)
    - 'suicidios_provincias': Defunciones por suicidio por provincia y sexo (52 provincias + Total)

    Parámetros:
    - `filtro_texto`: cláusulas separadas por coma (OR); palabras dentro de cada cláusula son AND.
      Ej.: '50,55,60', 'Nacional General', o 'Total' para obtener las 53 series (Total + 52 provincias) de ambos sexos.
    - `ultimos_periodos`: número de periodos más recientes (1 a 80; para 52 provincias usar 1 o 2).
    - `max_series`: máximo de series devueltas (hasta 60 si ultimos_periodos <= 4; hasta 15 si > 12).
    """
    key = indicador.strip().lower()
    spec = INE_SHORTCUTS.get(key)
    if spec is None:
        return {
            "source": "INE (atajo rápido)",
            "error": f"Indicador '{indicador}' no reconocido.",
            "indicadores_disponibles": {k: v["titulo"] for k, v in INE_SHORTCUTS.items()},
        }

    nult = max(1, min(ultimos_periodos, 80))
    series_cap = 15 if nult > 12 else 60
    max_s = max(1, min(max_series, series_cap))
    table_id = spec["table_id"]
    tv_filters: list[str] = list(spec.get("tv") or [])
    cache_key = f"ine_fast:{table_id}:{tv_filters}:{nult}"

    try:
        raw_series = CACHE.get(cache_key)
        api_url = f"{INE_DATA_BASE}/{table_id}?nult={nult}"
        if raw_series is None:
            import httpx
            from ..http_client import DEFAULT_HEADERS

            qparams: list[tuple[str, str]] = [("nult", str(nult))]
            for tv in tv_filters:
                qparams.append(("tv", tv))
            async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
                resp = await client.get(f"{INE_DATA_BASE}/{table_id}", params=qparams, headers=DEFAULT_HEADERS)
                resp.raise_for_status()
                raw_series = resp.json()
                api_url = str(resp.url)
            CACHE.set(cache_key, raw_series, ttl_seconds=1800)

        rows = []
        for s in raw_series if isinstance(raw_series, list) else []:
            nombre = str(s.get("Nombre") or "").strip()
            if not matches_series_filter(nombre, filtro_texto):
                continue
            datos_map: dict[str, Any] = {}
            for p in (s.get("Data") or [])[:nult]:
                if p.get("Valor") is None:
                    continue
                datos_map[format_ine_period(p.get("Anyo"), p.get("FK_Periodo"))] = p.get("Valor")
            if not datos_map:
                continue
            rows.append({"serie": nombre, "datos": datos_map})
            if len(rows) >= max_s:
                break

        res_obj: dict[str, Any] = {
            "source": {
                "organismo": "Instituto Nacional de Estadística (INE)",
                "tabla_id": table_id,
                "titulo": spec["titulo"],
                "unidad_referencia": spec["unidad"],
                "url": INE_TABLE_URL.format(table_id=table_id),
                "api_url": api_url,
            },
            "filtro_aplicado": filtro_texto or None,
            "ultimos_periodos_solicitados": nult,
            "total_series_devueltas": len(rows),
            "series": rows,
        }
        if not rows and isinstance(raw_series, list) and raw_series:
            res_obj["muestra_series_disponibles"] = [
                str(s.get("Nombre") or "").strip() for s in raw_series[:6]
            ]
        return res_obj
    except Exception as exc:
        return format_http_error(f"INE Tabla {table_id}", exc)
