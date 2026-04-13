"""Unit tests for live call capacity module (in-process fallback)."""
import pytest
from unittest.mock import patch


class TestInProcessFallback:
    """Test the in-process counter fallback when Redis is unavailable."""

    def test_acquire_and_release(self):
        from app.utils.live_call_capacity import try_acquire_live_slot, release_live_slot

        with patch("app.utils.live_call_capacity._redis", return_value=None):
            acquired = try_acquire_live_slot("tenant-1")
            assert acquired is True
            release_live_slot("tenant-1")

    def test_should_reject_returns_false_when_unlimited(self):
        from app.utils.live_call_capacity import should_reject_new_dial
        with patch("app.utils.live_call_capacity.get_settings") as mock_settings:
            s = mock_settings.return_value
            s.MAX_CONCURRENT_LIVE_CALLS_GLOBAL = 0
            s.MAX_CONCURRENT_LIVE_CALLS_PER_TENANT = 0
            assert should_reject_new_dial("t1") is False
