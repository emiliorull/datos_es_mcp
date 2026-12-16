"""Basic unit tests for datos-es-mcp core helpers."""

import base64
import json
import time

from datos_es_mcp.cache import TTLCache
from datos_es_mcp.tools.energia import decode_aemet_jwt_expiry
from datos_es_mcp.tools.eurostat import flatten_jsonstat
from datos_es_mcp.tools.ine_atajos import format_ine_period, matches_series_filter


def test_ttl_cache_eviction_and_expiry():
    c = TTLCache(max_items=2)
    c.set("a", 1, ttl_seconds=60)
    c.set("b", 2, ttl_seconds=60)
    c.set("c", 3, ttl_seconds=60)
    assert c.get("a") is None
    assert c.get("b") == 2
    assert c.get("c") == 3


def test_decode_aemet_jwt_expiry():
    future_exp = int(time.time()) + 86400 * 30
    payload = base64.urlsafe_b64encode(json.dumps({"exp": future_exp}).encode()).decode().rstrip("=")
    token = f"hdr.{payload}.sig"
    info = decode_aemet_jwt_expiry(token)
    assert info["valid_jwt"] is True
    assert info["expired"] is False
    assert 29 <= info["days_remaining"] <= 31


def test_flatten_jsonstat():
    sample = {
        "id": ["geo", "time"],
        "size": [2, 2],
        "dimension": {
            "geo": {"category": {"index": {"ES": 0, "DE": 1}, "label": {"ES": "Spain", "DE": "Germany"}}},
            "time": {"category": {"index": {"2024": 0, "2025": 1}, "label": {"2024": "2024", "2025": "2025"}}},
        },
        "value": {"0": 2.8, "1": 2.5, "2": 2.4, "3": 2.1},
    }
    rows = flatten_jsonstat(sample)
    assert len(rows) == 4
    assert rows[0]["geo"] == "ES"
    assert rows[0]["time"] == "2024"
    assert rows[0]["value"] == 2.8


def test_format_ine_period():
    assert format_ine_period(2026, 21) == "T3 2026"
    assert format_ine_period(2026, 11) == "Noviembre 2026"
    assert format_ine_period(2025, 28) == "Anual 2025"


def test_matches_series_filter():
    assert matches_series_filter("Nacional. General. Índice.", "Nacional General") is True
    assert matches_series_filter("Andalucía. General. Índice.", "Nacional General") is False
    assert matches_series_filter("Ambos sexos. De 55 a 59 años.", "50,55,60") is True
