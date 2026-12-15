"""BDNS (Base de Datos Nacional de Subvenciones) REST API tools."""

from typing import Any

from ..http_client import fetch_json, format_http_error

BDNS_BASE = "https://www.infosubvenciones.es/bdnstrans/api"


async def bdns_buscar_convocatorias(
    descripcion: str = "",
    fecha_desde: str = "",
    fecha_hasta: str = "",
    pagina: int = 0,
    tamano: int = 10,
) -> dict[str, Any]:
    """Busca convocatorias públicas de subvenciones en la BDNS (fechas en DD/MM/YYYY)."""
    params: dict[str, Any] = {
        "vpd": "GE",
        "page": max(0, pagina),
        "pageSize": max(1, min(tamano, 25)),
    }
    if descripcion.strip():
        params["descripcion"] = descripcion.strip()
        params["descripcionTipoBusqueda"] = 1
    if fecha_desde.strip():
        params["fechaDesde"] = fecha_desde.strip()
    if fecha_hasta.strip():
        params["fechaHasta"] = fecha_hasta.strip()
    try:
        data, url = await fetch_json(f"{BDNS_BASE}/convocatorias/busqueda", params=params)
        items = []
        for c in data.get("content", []):
            num = c.get("numeroConvocatoria")
            items.append(
                {
                    "numero_convocatoria": num,
                    "descripcion": c.get("descripcion"),
                    "organo": c.get("nivel3") or c.get("nivel2") or c.get("nivel1"),
                    "administracion": c.get("nivel1"),
                    "fecha_recepcion": c.get("fechaRecepcion"),
                    "mrr": c.get("mrr"),
                    "url_oficial": f"https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/{num}"
                    if num
                    else None,
                }
            )
        return {
            "source": {
                "organismo": "Base de Datos Nacional de Subvenciones (BDNS / IGAE)",
                "url": "https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias",
                "api_url": url,
            },
            "total_elementos": data.get("totalElements"),
            "pagina": data.get("number"),
            "convocatorias": items,
        }
    except Exception as exc:
        return format_http_error("BDNS Convocatorias", exc)


async def bdns_buscar_concesiones(
    beneficiario: str = "",
    descripcion: str = "",
    fecha_desde: str = "",
    fecha_hasta: str = "",
    pagina: int = 0,
    tamano: int = 15,
) -> dict[str, Any]:
    """Busca concesiones reales de subvenciones en la BDNS (quién cobró, importe, convocatoria y fecha)."""
    params: dict[str, Any] = {
        "vpd": "GE",
        "page": max(0, pagina),
        "pageSize": max(1, min(tamano, 25)),
    }
    if beneficiario.strip():
        params["beneficiario"] = beneficiario.strip()
    if descripcion.strip():
        params["descripcion"] = descripcion.strip()
    if fecha_desde.strip():
        params["fechaDesde"] = fecha_desde.strip()
    if fecha_hasta.strip():
        params["fechaHasta"] = fecha_hasta.strip()
    try:
        data, url = await fetch_json(f"{BDNS_BASE}/concesiones/busqueda", params=params)
        items = []
        for c in data.get("content", []):
            num = c.get("numeroConvocatoria")
            items.append(
                {
                    "cod_concesion": c.get("codConcesion"),
                    "fecha_concesion": c.get("fechaConcesion"),
                    "beneficiario": c.get("beneficiario"),
                    "importe_eur": c.get("importe"),
                    "ayuda_equivalente_eur": c.get("ayudaEquivalente"),
                    "convocatoria": c.get("convocatoria"),
                    "numero_convocatoria": num,
                    "organo": c.get("nivel3") or c.get("nivel2") or c.get("nivel1"),
                    "instrumento": c.get("instrumento"),
                    "url_oficial": f"https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/{num}"
                    if num
                    else "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones",
                }
            )
        return {
            "source": {
                "organismo": "Base de Datos Nacional de Subvenciones (BDNS / IGAE)",
                "url": "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones",
                "api_url": url,
            },
            "total_elementos": data.get("totalElements"),
            "pagina": data.get("number"),
            "concesiones": items,
        }
    except Exception as exc:
        return format_http_error("BDNS Concesiones", exc)
