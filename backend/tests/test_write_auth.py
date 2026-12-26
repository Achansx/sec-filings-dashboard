"""
Tests for the API key guard on write endpoints.

These tests do not need a database: the guard rejects the request before
the handler runs, and the session dependency is replaced with a stub.
"""
import httpx
import pytest

from app.api.deps import get_db
from app.core.config import settings
from app.main import app

WRITE_REQUESTS = [
    ("POST", "/api/v1/companies"),
    ("PATCH", "/api/v1/companies/0001234567"),
    ("DELETE", "/api/v1/companies/0001234567"),
    ("POST", "/api/v1/filings"),
    ("PATCH", "/api/v1/filings/00000000-0000-0000-0000-000000000000"),
    ("DELETE", "/api/v1/filings/00000000-0000-0000-0000-000000000000"),
]


@pytest.fixture
async def guarded_client():
    """Client with a stub session and the real API key guard."""

    async def no_db():
        yield None

    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = no_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()
    app.dependency_overrides.update(saved)


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", WRITE_REQUESTS)
async def test_write_refused_when_no_key_is_configured(guarded_client, monkeypatch, method, path):
    monkeypatch.setattr(settings, "API_KEY", None)
    response = await guarded_client.request(method, path, json={}, headers={"X-API-Key": "anything"})
    assert response.status_code == 503


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", WRITE_REQUESTS)
async def test_write_refused_without_key(guarded_client, monkeypatch, method, path):
    monkeypatch.setattr(settings, "API_KEY", "test-key")
    response = await guarded_client.request(method, path, json={})
    assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", WRITE_REQUESTS)
async def test_write_refused_with_wrong_key(guarded_client, monkeypatch, method, path):
    monkeypatch.setattr(settings, "API_KEY", "test-key")
    response = await guarded_client.request(method, path, json={}, headers={"X-API-Key": "wrong"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_correct_key_passes_the_guard(guarded_client, monkeypatch):
    """With the right key the request reaches validation (422), not the guard."""
    monkeypatch.setattr(settings, "API_KEY", "test-key")
    response = await guarded_client.post("/api/v1/companies", json={}, headers={"X-API-Key": "test-key"})
    assert response.status_code == 422
