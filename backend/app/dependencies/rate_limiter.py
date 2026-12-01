"""
Simple in-memory rate limiter for FastAPI endpoints.
"""

import os
import time
import asyncio
from fastapi import HTTPException, Request, status, Depends
from typing import Dict, Tuple, Optional, Callable

# In-memory storage for rate limiting
# Structure: {ip_address: (request_count, start_time)}
request_counts: Dict[str, Tuple[int, float]] = {}
rate_limit_lock = asyncio.Lock()

# Bound the tracker so a flood of unique source IPs can't grow memory
# without limit. When the cap is hit, entries whose window has already
# expired are evicted first.
MAX_TRACKED_IPS = 50_000

# Trust X-Forwarded-For only when explicitly enabled — uvicorn is started
# without --proxy-headers, so request.client is the direct peer. Set
# RATE_LIMIT_TRUST_PROXY=1 only when the app sits behind a known proxy
# that sets X-Forwarded-For correctly.
_TRUST_PROXY = os.getenv("RATE_LIMIT_TRUST_PROXY", "").lower() in ("1", "true", "yes")


def client_ip(request: Request) -> str:
    """
    Resolve the client IP for rate limiting.

    Uses X-Forwarded-For (first hop) only when RATE_LIMIT_TRUST_PROXY is
    enabled; otherwise falls back to the direct connection peer. Without
    the flag, a spoofed XFF header could not be used to evade the limiter
    or to get a third party's bucket banned.
    """
    if _TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    return request.client.host if request.client else "unknown"


async def in_memory_rate_limiter(
    request: Request,
    times: int = 10,
    seconds: int = 60,
    error_message: str = "Rate limit exceeded"
) -> None:
    """
    A simple in-memory rate limiter that can be used as a FastAPI dependency.
    
    Args:
        request: The FastAPI request object
        times: Maximum number of requests allowed in the time window
        seconds: Time window in seconds
        error_message: Error message to return when rate limit is exceeded
    
    Raises:
        HTTPException: When rate limit is exceeded
    """
    ip = client_ip(request)
    
    async with rate_limit_lock:
        current_time = time.time()
        
        # Get current count and start time for this IP
        count, start_time = request_counts.get(ip, (0, current_time))
        
        # Reset if time window has passed
        if current_time - start_time > seconds:
            count = 0
            start_time = current_time
        
        # Check if rate limit exceeded
        if count >= times:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=error_message
            )
        
        # Update count
        request_counts[ip] = (count + 1, start_time)

        # Evict expired entries if the tracker grows past the cap
        if len(request_counts) > MAX_TRACKED_IPS:
            expired = [k for k, (_, t) in request_counts.items()
                       if current_time - t > seconds]
            for k in expired:
                request_counts.pop(k, None)
            # Still over the cap after eviction: drop the oldest entries
            if len(request_counts) > MAX_TRACKED_IPS:
                for k in sorted(request_counts, key=lambda k: request_counts[k][1])[
                        : len(request_counts) - MAX_TRACKED_IPS]:
                    request_counts.pop(k, None)


def create_rate_limiter(times: int = 10, seconds: int = 60) -> Callable:
    """
    Create a rate limiter dependency with the specified parameters.
    
    Args:
        times: Maximum number of requests allowed in the time window
        seconds: Time window in seconds
        
    Returns:
        A dependency function for FastAPI
    """
    async def rate_limit_dependency(request: Request) -> None:
        await in_memory_rate_limiter(request, times, seconds)
    
    return rate_limit_dependency
