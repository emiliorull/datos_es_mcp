"""Google Fact Check Tools API (IFCN accredited verifiers: Maldita, Newtral, EFE Verifica, Verificat)."""

from typing import Any

from ..config import GOOGLE_FACTCHECK_API_KEY
from ..http_client import fetch_json, format_http_error


async def factcheck_search(
    query: str,
    language_code: str = "es",
    page_size: int = 10,
) -> dict[str, Any]:
    """Busca verificaciones previas de afirmaciones o bulos en Google Fact Check Tools API."""
    if not GOOGLE_FACTCHECK_API_KEY:
        return {
            "source": "Google Fact Check Tools API",
            "configured": False,
            "error": (
                "GOOGLE_FACTCHECK_API_KEY no está configurada en .env. "
                "Crea una Clave de API (AIza...) en Google Cloud Console con 'Fact Check Tools API' activada "
                "y añádela a /opt/datos-es-mcp/.env."
            ),
        }
    try:
        data, url = await fetch_json(
            "https://factchecktools.googleapis.com/v1alpha1/claims:search",
            params={
                "query": query.strip(),
                "languageCode": language_code,
                "pageSize": max(1, min(page_size, 20)),
                "key": GOOGLE_FACTCHECK_API_KEY,
            },
        )
        claims = []
        for c in data.get("claims", [])[:page_size]:
            reviews = [
                {
                    "publisher": r.get("publisher", {}).get("name"),
                    "site": r.get("publisher", {}).get("site"),
                    "url": r.get("url"),
                    "title": r.get("title"),
                    "rating": r.get("textualRating"),
                    "review_date": r.get("reviewDate"),
                }
                for r in c.get("claimReview", [])
            ]
            claims.append(
                {
                    "text": c.get("text"),
                    "claimant": c.get("claimant"),
                    "claim_date": c.get("claimDate"),
                    "reviews": reviews,
                }
            )
        return {
            "source": {
                "organismo": "Google Fact Check Tools API (IFCN)",
                "url": "https://toolbox.google.com/factcheck/explorer",
            },
            "total": len(claims),
            "claims": claims,
        }
    except Exception as exc:
        return format_http_error("Google Fact Check Tools API", exc)
