from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.services.demo_owner_sync import sync_demo_owner_user


@patch("app.services.demo_owner_sync.get_settings")
def test_sync_skips_when_env_incomplete(mock_settings):
    mock_settings.return_value = MagicMock(
        DEMO_TENANT_ID="",
        DEMO_OWNER_EMAIL="a@b.com",
        DEMO_OWNER_PASSWORD="secret",
    )
    db = MagicMock()
    assert sync_demo_owner_user(db) is False
    db.commit.assert_not_called()
