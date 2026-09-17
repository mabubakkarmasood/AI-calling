"""Unit tests for authentication utilities."""
import pytest
from datetime import timedelta


class TestPasswordHashing:
    def test_hash_and_verify(self):
        from app.utils.auth_utils import hash_password, verify_password
        hashed = hash_password("secureP@ss123")
        assert verify_password("secureP@ss123", hashed) is True
        assert verify_password("wrongpassword", hashed) is False

    def test_hash_is_unique(self):
        from app.utils.auth_utils import hash_password
        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2  # bcrypt salts make each hash unique


class TestJWT:
    def test_create_access_token_contains_claims(self, settings):
        from app.utils.auth_utils import create_access_token, decode_token
        token = create_access_token(data={"sub": "user-1", "tenant_id": "tenant-1"})
        payload = decode_token(token)
        assert payload["sub"] == "user-1"
        assert payload["tenant_id"] == "tenant-1"
        assert payload["type"] == "access"
        assert "jti" in payload
        assert "exp" in payload

    def test_create_refresh_token(self, settings):
        from app.utils.auth_utils import create_refresh_token, decode_token
        token = create_refresh_token(data={"sub": "user-1", "tenant_id": "tenant-1"})
        payload = decode_token(token)
        assert payload["type"] == "refresh"
        assert payload["sub"] == "user-1"

    def test_decode_refresh_token_rejects_access(self, settings):
        from app.utils.auth_utils import create_access_token, decode_refresh_token
        from fastapi import HTTPException
        token = create_access_token(data={"sub": "u"})
        with pytest.raises(HTTPException) as exc_info:
            decode_refresh_token(token)
        assert exc_info.value.status_code == 401

    def test_expired_token_raises(self, settings):
        from app.utils.auth_utils import create_access_token, decode_token
        from fastapi import HTTPException
        token = create_access_token(
            data={"sub": "u"},
            expires_delta=timedelta(seconds=-1),
        )
        with pytest.raises(HTTPException) as exc_info:
            decode_token(token)
        assert exc_info.value.status_code == 401

    def test_jti_uniqueness(self, settings):
        from app.utils.auth_utils import create_access_token, decode_token
        t1 = create_access_token(data={"sub": "u"})
        t2 = create_access_token(data={"sub": "u"})
        assert decode_token(t1)["jti"] != decode_token(t2)["jti"]


class TestHealthEndpoints:
    def test_ping(self, client):
        resp = client.get("/ping")
        assert resp.status_code == 200
        assert resp.json()["pong"] is True

    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"

    def test_root(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "docs" in resp.json()


class TestRegisterFlow:
    def test_register_sends_verification_code(self, client, monkeypatch):
        from app.services import email_service as email_service_module

        monkeypatch.setattr(
            email_service_module.EmailService,
            "send_verification_code",
            lambda self, email: ("123456", __import__("datetime").datetime.utcnow(), True),
        )

        resp = client.post(
            "/api/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "securepass123",
                "full_name": "New User",
            },
        )
        assert resp.status_code == 201
        assert "Verification code sent" in resp.json()["message"]

    def test_register_fails_when_email_not_delivered(self, client, monkeypatch):
        from app.services import email_service as email_service_module

        monkeypatch.setattr(
            email_service_module.EmailService,
            "send_verification_code",
            lambda self, email: ("123456", __import__("datetime").datetime.utcnow(), False),
        )

        resp = client.post(
            "/api/auth/register",
            json={
                "email": "blocked@example.com",
                "password": "securepass123",
                "full_name": "Blocked User",
            },
        )
        assert resp.status_code == 503
        assert "Could not send verification email" in resp.json()["detail"]

    def test_register_rejects_short_password(self, client):
        resp = client.post(
            "/api/auth/register",
            json={
                "email": "shortpw@example.com",
                "password": "short",
                "full_name": "Short PW",
            },
        )
        assert resp.status_code == 422
