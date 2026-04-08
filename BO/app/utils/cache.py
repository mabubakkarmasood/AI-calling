"""
Redis caching utilities for frequently accessed data.
Reduces database load and improves response times.
"""
import json
import logging
from typing import Optional, Any, Callable
import redis
from functools import wraps
from app.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Initialize Redis client for caching
try:
    cache_client = redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        db=1,  # Use different DB than rate limiting
    )
    cache_client.ping()
except Exception as e:
    logger.warning(f"Redis cache not available: {e}")
    cache_client = None


def get_cache_key(prefix: str, *args, **kwargs) -> str:
    """Generate a cache key from prefix and arguments."""
    key_parts = [prefix]
    if args:
        key_parts.extend(str(arg) for arg in args)
    if kwargs:
        key_parts.extend(f"{k}:{v}" for k, v in sorted(kwargs.items()))
    return ":".join(key_parts)


def cache_get(key: str, default: Any = None) -> Optional[Any]:
    """Get a value from cache."""
    if not cache_client:
        return default
    
    try:
        value = cache_client.get(key)
        if value is None:
            return default
        return json.loads(value)
    except Exception as e:
        logger.error(f"Cache get error for key {key}: {e}")
        return default


def cache_set(key: str, value: Any, ttl: Optional[int] = None) -> bool:
    """Set a value in cache with optional TTL."""
    if not cache_client:
        return False
    
    try:
        ttl = ttl or settings.REDIS_CACHE_TTL
        serialized = json.dumps(value, default=str)
        cache_client.setex(key, ttl, serialized)
        return True
    except Exception as e:
        logger.error(f"Cache set error for key {key}: {e}")
        return False


def cache_delete(key: str) -> bool:
    """Delete a value from cache."""
    if not cache_client:
        return False
    
    try:
        cache_client.delete(key)
        return True
    except Exception as e:
        logger.error(f"Cache delete error for key {key}: {e}")
        return False


def cache_delete_pattern(pattern: str) -> int:
    """Delete all keys matching a pattern."""
    if not cache_client:
        return 0
    
    try:
        keys = cache_client.keys(pattern)
        if keys:
            return cache_client.delete(*keys)
        return 0
    except Exception as e:
        logger.error(f"Cache delete pattern error for {pattern}: {e}")
        return 0


def cached(ttl: Optional[int] = None, key_prefix: Optional[str] = None):
    """
    Decorator to cache function results.
    
    Usage:
        @cached(ttl=300, key_prefix="user")
        def get_user(user_id: str):
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generate cache key
            prefix = key_prefix or func.__name__
            cache_key = get_cache_key(prefix, *args, **kwargs)
            
            # Try to get from cache
            cached_value = cache_get(cache_key)
            if cached_value is not None:
                return cached_value
            
            # Call function and cache result
            result = func(*args, **kwargs)
            cache_set(cache_key, result, ttl)
            return result
        
        return wrapper
    return decorator
