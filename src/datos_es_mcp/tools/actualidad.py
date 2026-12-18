"""Current-events verification tool (Google News España RSS + Wikipedia ES API, no API key required)."""

import asyncio
from datetime import datetime, timezone
import re
from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET

from ..cache import CACHE
from ..http_client import fetch_json, fetch_text

WIKI_API = "https://es.wikipedia.org/w/api.php"
WIKI_HEADERS = {"User-Agent": "datos-es-mcp/0.1 (factcheck-es; https://github.com/emiliorull/datos_es_mcp)"}


async def _fetch_google_news(query: str, max_items: int) -> list[dict[str, Any]]:
    url = f"https://news.google.com/rss/search?q={quote(query)}&hl=es&gl=ES&ceid=ES:es"
    try:
        xml_text, _, _ = await fetch_text(
            url,
            headers={"Accept": "application/rss+xml, application/xml, text/xml"},
            max_bytes=512_000,
            timeout=15.0,
        )
        root = ET.fromstring(xml_text)
        items = []
        for it in root.findall(".//item")[:max_items]:
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub_date = (it.findtext("pubDate") or "").strip()
            source_el = it.find("source")
            source_name = (source_el.text or "").strip() if source_el is not None and source_el.text else ""
            items.append(
                {
                    "titulo": title,
                    "fecha": pub_date,
                    "medio": source_name,
                    "url": link,
                }
            )
        return items
    except Exception:
        return []


async def _fetch_wikipedia_es(query: str) -> dict[str, Any] | None:
    try:
        data, _ = await fetch_json(
            WIKI_API,
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "format": "json",
                "srlimit": 2,
            },
            headers=WIKI_HEADERS,
            timeout=12.0,
        )
        hits = (data.get("query") or {}).get("search") or []
        if not hits:
            return None
        top = hits[0]
        title = top.get("title", "")
        page_id = top.get("pageid")
        extract_data, _ = await fetch_json(
            WIKI_API,
            params={
                "action": "query",
                "pageids": str(page_id),
                "prop": "extracts",
                "exintro": "1",
                "explaintext": "1",
                "exchars": "1800",
                "format": "json",
            },
            headers=WIKI_HEADERS,
            timeout=12.0,
        )
        pages = (extract_data.get("query") or {}).get("pages") or {}
        extract = (pages.get(str(page_id)) or {}).get("extract", "").strip()
        clean_snip = re.sub(r"<[^>]+>", "", top.get("snippet", "")).strip()
        return {
            "titulo": title,
            "url": f"https://es.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
            "resumen": extract or clean_snip,
        }
    except Exception:
        return None


async def actualidad_buscar(consulta: str, max_noticias: int = 6) -> dict[str, Any]:
    """Busca actualidad reciente en España (Google News España RSS + Wikipedia ES) para verificar hechos recientes (2025-2026), elecciones, convocatorias o noticias fuera del cutoff del modelo."""
    q = consulta.strip()
    if not q:
        return {"source": "Actualidad ES", "error": "Indica una consulta de búsqueda."}
    limit = max(1, min(max_noticias, 10))
    cache_key = f"actualidad:{q.lower()}:{limit}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached

    news, wiki = await asyncio.gather(_fetch_google_news(q, limit), _fetch_wikipedia_es(q))
    result = {
        "source": {
            "organismo": "Actualidad España (Google News RSS + Wikipedia ES)",
            "fecha_consulta_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        },
        "consulta": q,
        "wikipedia_es": wiki,
        "noticias_recientes": news,
        "nota": (
            "Usa estas fuentes para confirmar hechos recientes (elecciones, fechas, cargos, normas recientes). "
            "Para cifras oficiales definitivas, contrasta siempre con INE, BOE, Eurostat o BDNS si ya están publicadas."
        ),
    }
    CACHE.set(cache_key, result, ttl_seconds=600)
    return result
