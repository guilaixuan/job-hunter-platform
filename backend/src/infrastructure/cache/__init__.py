"""
Cache module - Redis client exports.

Provides:
- RedisClient: async Redis client wrapper with lazy connection and default 3-day TTL
- redis_client: global singleton instance, shared across the application
"""

from .redis_client import RedisClient, redis_client

__all__ = ["RedisClient", "redis_client"]
