"""Environment configuration for datos-es-mcp."""

import os

MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "http")
HTTP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
HTTP_PORT_RAW = os.getenv("MCP_PORT", "8000")

AEMET_API_KEY = os.getenv("AEMET_API_KEY", "").strip()
AEMET_EXPIRY_WARN_DAYS = int(os.getenv("AEMET_EXPIRY_WARN_DAYS", "15"))

GOOGLE_FACTCHECK_API_KEY = os.getenv("GOOGLE_FACTCHECK_API_KEY", "").strip()

HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "25.0"))
MAX_DOWNLOAD_BYTES = int(os.getenv("MAX_DOWNLOAD_BYTES", str(2 * 1024 * 1024)))  # 2 MiB cap for CSV/JSON resources
CACHE_MAX_ITEMS = int(os.getenv("CACHE_MAX_ITEMS", "256"))

SERVER_INSTRUCTIONS = """
Servidor MCP unificado de fuentes oficiales de España y la UE para verificación de hechos e informes rigurosos.
Reglas:
1. Usa siempre datos primarios oficiales y cita el campo `source` (organismo + URL) en tu respuesta.
2. Nunca inventes cifras ni fechas que no aparezcan en las respuestas de las herramientas.
3. Para verificaciones de bulos, consulta primero `factcheck_search` (si está activo) y luego contrasta con la fuente primaria (BOE, BDNS, BdE, Eurostat, REE, AEMET, datos.gob.es o el servidor `ine`).
""".strip()
