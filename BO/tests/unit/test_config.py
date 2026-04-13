"""Unit tests for configuration and settings validation."""
import pytest
import os


class TestSettings:
    def test_settings_loads(self, settings):
        assert settings.APP_NAME
        assert settings.SECRET_KEY
        assert settings.ALGORITHM == "HS256"

    def test_access_token_expire_default(self, settings):
        assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 30

    def test_refresh_token_expire_default(self, settings):
        assert settings.REFRESH_TOKEN_EXPIRE_DAYS == 7

    def test_live_call_capacity_defaults(self, settings):
        assert settings.MAX_CONCURRENT_LIVE_CALLS_GLOBAL == 0
        assert settings.MAX_CONCURRENT_LIVE_CALLS_PER_TENANT == 0


class TestRateLimitConfig:
    def test_rate_limit_defaults(self, settings):
        assert settings.RATE_LIMIT_ENABLED is True
        assert settings.RATE_LIMIT_PER_MINUTE > 0
        assert settings.RATE_LIMIT_PER_HOUR > 0
