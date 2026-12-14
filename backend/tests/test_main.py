"""Tests for app.main middleware and operational endpoints."""

import uuid

import httpx
import pytest

from app.config import settings
from app.main import app


@pytest.mark.asyncio
async def test_request_id_header_echoes_inbound_value():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.get("/health", headers={"X-Request-ID": "abc-123"})

    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == "abc-123"


@pytest.mark.asyncio
async def test_request_id_header_generated_when_missing():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.get("/health")

    assert resp.status_code == 200
    generated = resp.headers.get("X-Request-ID")
    assert generated is not None
    uuid.UUID(generated)


@pytest.mark.asyncio
async def test_metrics_served_with_token(monkeypatch):
    monkeypatch.setattr(settings, "metrics_token", "s3cret")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await client.get("/health")
        resp = await client.get("/metrics", headers={"Authorization": "Bearer s3cret"})

    assert resp.status_code == 200
    assert "http_requests_total" in resp.text or "http_request_duration_seconds" in resp.text


@pytest.mark.asyncio
@pytest.mark.parametrize("token, header", [
    (None, None),             # not configured: disabled
    ("s3cret", None),         # configured, no credentials
    ("s3cret", "Bearer nope"),
])
async def test_metrics_hidden_without_valid_token(monkeypatch, token, header):
    monkeypatch.setattr(settings, "metrics_token", token)
    headers = {"Authorization": header} if header else {}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.get("/metrics", headers=headers)

    assert resp.status_code == 404
