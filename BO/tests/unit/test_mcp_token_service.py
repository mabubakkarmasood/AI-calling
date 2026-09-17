"""MCP token hashing tests."""
import uuid

from app.services.mcp_tool_token_service import TOKEN_PREFIX, _hash_token


def test_token_hash_deterministic():
    raw = TOKEN_PREFIX + "test_secret_value_12345"
    assert _hash_token(raw) == _hash_token(raw)
    assert _hash_token(raw) != _hash_token(raw + "x")
