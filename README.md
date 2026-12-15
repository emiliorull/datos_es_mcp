# datos-es-mcp

Servidor MCP unificado (Streamable HTTP / stdio) para consultar fuentes oficiales de España y Europa en procesos de verificación de datos (fact-checking) e informes económicos, legales y estadísticos.

## Fuentes integradas
- **Legislación:** BOE Datos Abiertos (legislación consolidada y sumarios)
- **Subvenciones:** BDNS (Sistema Nacional de Publicidad de Subvenciones — convocatorias y concesiones)
- **Economía y finanzas:** Banco de España (BdE)
- **Comparativas europeas e internacionales:** Eurostat (JSON-stat 2.0), Banco Mundial, OCDE (SDMX)
- **Energía y clima:** REData (Red Eléctrica de España), AEMET OpenData (con monitorización de caducidad de JWT en `/health/aemet`)
- **Catálogo agregador (SEPE, AEAT, IGAE, Criminalidad Interior, OPI, CGPJ):** `datos.gob.es` (búsqueda + lector seguro de recursos CSV/JSON)
- **Verificación previa:** Google Fact Check Tools API

## Despliegue rápido con Docker Compose
1. Copiar `.env.example` a `.env` y rellenar `AEMET_API_KEY` y (opcionalmente) `GOOGLE_FACTCHECK_API_KEY`.
2. Asegurarse de que existe la red externa `n8n_default`.
3. Ejecutar:
   ```bash
   docker compose up -d --build
   ```

## Endpoints internos
- MCP Streamable HTTP: `http://datos-es-mcp:8000/mcp`
- Salud general: `http://datos-es-mcp:8000/health`
- Monitorización de clave AEMET: `http://datos-es-mcp:8000/health/aemet`
