"""Unified MCP Server for official Spanish & European public data sources."""

from starlette.requests import Request
from starlette.responses import JSONResponse
from mcp.server.mcpserver import MCPServer

from .config import HTTP_HOST, HTTP_PORT_RAW, MCP_TRANSPORT, SERVER_INSTRUCTIONS
from .tools.actualidad import actualidad_buscar
from .tools.bde import bde_series
from .tools.bdns import bdns_buscar_concesiones, bdns_buscar_convocatorias
from .tools.boe import boe_buscar_legislacion, boe_obtener_ley, boe_sumario
from .tools.datosgob import datosgob_buscar, datosgob_leer_recurso
from .tools.energia import aemet_climatologia, aemet_estaciones, check_aemet_key_status, ree_datos
from .tools.eurostat import eurostat_consultar
from .tools.factcheck import factcheck_search
from .tools.ine_atajos import ine_indicador_rapido
from .tools.intl import oecd_consultar, worldbank_indicador

mcp = MCPServer("datos_es_mcp", instructions=SERVER_INSTRUCTIONS)

# Register read-only tools across all official data domains
mcp.add_tool(factcheck_search, description="Busca verificaciones previas (Maldita, Newtral, EFE Verifica, Verificat) en Google Fact Check Tools API.")
mcp.add_tool(actualidad_buscar, description="Busca actualidad reciente en España (Google News España RSS + Wikipedia ES) para verificar hechos recientes de 2025-2026 (elecciones, resultados, leyes recientes, noticias) fuera del cutoff del modelo.")
mcp.add_tool(boe_buscar_legislacion, description="Busca leyes, reales decretos y normativa consolidada vigente en el BOE.")
mcp.add_tool(boe_obtener_ley, description="Obtiene metadatos y texto consolidado vigente de una ley del BOE por su identificador (ej. BOE-A-2015-10566).")
mcp.add_tool(boe_sumario, description="Obtiene el sumario diario del BOE para una fecha YYYYMMDD.")
mcp.add_tool(bdns_buscar_convocatorias, description="Busca convocatorias de subvenciones en la Base de Datos Nacional de Subvenciones (BDNS).")
mcp.add_tool(bdns_buscar_concesiones, description="Busca concesiones reales de subvenciones en la BDNS (beneficiario, importe, órgano y fecha).")
mcp.add_tool(bde_series, description="Consulta series estadísticas oficiales del Banco de España (Euríbor, Deuda PDE, tipos BCE, hipotecas o códigos propios).")
mcp.add_tool(eurostat_consultar, description="Consulta datasets armonizados de Eurostat (JSON-stat 2.0) para comparar España con la UE-27 y otros países europeos.")
mcp.add_tool(worldbank_indicador, description="Consulta indicadores internacionales del Banco Mundial (PIB, gasto sanitario, educación, Gini...).")
mcp.add_tool(oecd_consultar, description="Consulta indicadores de la OCDE mediante la API SDMX REST (PISA, fiscalidad, productividad, salarios...).")
mcp.add_tool(ree_datos, description="Consulta REData de Red Eléctrica de España: mix de generación eléctrica, demanda, precios y saldos internacionales.")
mcp.add_tool(aemet_estaciones, description="Busca estaciones meteorológicas de AEMET por provincia o nombre para obtener su indicativo.")
mcp.add_tool(aemet_climatologia, description="Consulta registros climatológicos diarios históricos de AEMET (temperaturas, precipitaciones, viento) por estación y fechas.")
mcp.add_tool(check_aemet_key_status, name="aemet_estado_clave", description="Comprueba si la API Key de AEMET está operativa y cuántos días faltan para su caducidad.")
mcp.add_tool(datosgob_buscar, description="Busca datasets oficiales en datos.gob.es (SEPE, AEAT, IGAE, Criminalidad Interior, OPI, CGPJ, CCAA y ayuntamientos).")
mcp.add_tool(datosgob_leer_recurso, description="Descarga y previsualiza/filtra de forma segura un recurso CSV o JSON oficial obtenido en datos.gob.es.")
mcp.add_tool(ine_indicador_rapido, description="Atajo oficial de 1 solo paso a tablas clave del INE (hasta 60 series y 80 periodos): epa_paro_edad, epa_paro_ccaa, ipc_general, ipc_grupos, pib_trimestral, ipv_vivienda, poblacion_extranjera, poblacion_provincias, migraciones_flujos, saldo_migratorio y suicidios_provincias.")


@mcp.custom_route("/health", methods=["GET"])
async def health_endpoint(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "datos-es-mcp"})


@mcp.custom_route("/health/aemet", methods=["GET"])
async def aemet_health_endpoint(request: Request) -> JSONResponse:
    live = request.query_params.get("live", "true").lower() != "false"
    result = await check_aemet_key_status(live_check=live)
    code = 200 if result.get("status") in ("ok", "warning") else 503
    return JSONResponse(result, status_code=code)


_TRANSPORTS = {"stdio": "stdio", "http": "streamable-http", "streamable-http": "streamable-http"}


def main() -> None:
    transport = _TRANSPORTS.get(MCP_TRANSPORT.strip().lower())
    if transport is None:
        raise SystemExit(f"MCP_TRANSPORT='{MCP_TRANSPORT}' no es válido: usa 'stdio' o 'http'.")
    if transport == "stdio":
        mcp.run(transport="stdio")
        return
    try:
        port = int(HTTP_PORT_RAW)
    except ValueError:
        raise SystemExit(f"MCP_PORT='{HTTP_PORT_RAW}' no es válido.") from None
    mcp.run(transport="streamable-http", host=HTTP_HOST, port=port)


if __name__ == "__main__":
    main()
