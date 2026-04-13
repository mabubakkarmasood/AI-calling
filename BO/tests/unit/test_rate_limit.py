"""Unit tests for rate-limiting middleware."""
import pytest
from unittest.mock import patch, MagicMock
from starlette.testclient import TestClient


class TestRateLimitMiddleware:
    def test_health_endpoint_bypasses_rate_limit(self, client):
        for _ in range(20):
            resp = client.get("/health")
            assert resp.status_code == 200

    def test_ping_endpoint_bypasses_rate_limit(self, client):
        for _ in range(20):
            resp = client.get("/ping")
            assert resp.status_code == 200

    def test_options_bypasses_rate_limit(self, client):
        resp = client.options("/api/auth/login")
        assert resp.status_code in (200, 405)
