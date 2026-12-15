"""Shared async HTTP helpers with safe timeouts and concise error formatting."""

from typing import Any
import httpx

from .config import HTTP_TIMEOUT

DEFAULT_HEADERS = {
    "User-Agent": "datos-es-mcp/0.1 (official-data-factcheck)",
    "Accept": "application/json",
}


async def fetch_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = HTTP_TIMEOUT,
    encoding: str | None = None,
) -> tuple[Any, str]:
    """Perform a GET request and return (parsed_json, final_url)."""
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        resp = await client.get(url, params=params, headers=req_headers)
        resp.raise_for_status()
        if encoding:
            resp.encoding = encoding
        return resp.json(), str(resp.url)


async def fetch_text(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = HTTP_TIMEOUT,
    max_bytes: int | None = None,
    encoding: str | None = None,
) -> tuple[str, str, str]:
    """Perform a GET request and return (text, content_type, final_url) with optional byte cap."""
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        async with client.stream("GET", url, params=params, headers=req_headers) as resp:
            resp.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            async for chunk in resp.aiter_bytes():
                if max_bytes is not None and total + len(chunk) > max_bytes:
                    chunks.append(chunk[: max_bytes - total])
                    break
                chunks.append(chunk)
                total += len(chunk)
            raw = b"".join(chunks)
            enc = encoding or resp.encoding or "utf-8"
            try:
                text = raw.decode(enc, errors="replace")
            except LookupError:
                text = raw.decode("utf-8", errors="replace")
            return text, resp.headers.get("content-type", ""), str(resp.url)


def format_http_error(source: str, exc: Exception) -> dict[str, Any]:
    """Return a consistent, LLM-friendly error payload."""
    if isinstance(exc, httpx.HTTPStatusError):
        return {
            "source": source,
            "error": f"HTTP {exc.response.status_code} al consultar {source}",
            "url": str(exc.request.url),
            "detail": exc.response.text[:300],
        }
    return {
        "source": source,
        "error": f"Error al consultar {source}: {type(exc).__name__}: {exc}",
    }
