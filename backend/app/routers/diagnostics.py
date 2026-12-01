"""
Diagnostics router for the Soleco API.
"""
import logging
import platform
import psutil
import os
import sys
import time
from typing import Dict, Any, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.database.utils import export_database_stats, cleanup_database
from app.utils.comprehensive_solana_diagnostic import run_full_health_check
from app.utils.solana_import_diagnostic import validate_imports
from app.dependencies.rate_limiter import create_rate_limiter

router = APIRouter(
    prefix="",  # Remove prefix since it's added by main.py
    tags=["Soleco Diagnostics"]
)

@router.get("/solana-health")
async def get_solana_health() -> Dict[str, Any]:
    """Get comprehensive Solana node health status"""
    return await run_full_health_check()

@router.get("/dependency-validation")
async def validate_dependencies() -> Dict[str, Any]:
    """Validate all Solana and local module dependencies"""
    return await validate_imports()

@router.get("/memory-usage", dependencies=[Depends(create_rate_limiter(times=2, seconds=5))])
async def get_memory_usage() -> Dict[str, float]:
    """Get current memory usage statistics"""
    process = psutil.Process()
    memory_info = process.memory_info()
    return {
        "rss": memory_info.rss,  # Resident Set Size
        "vms": memory_info.vms,  # Virtual Memory Size
        "percent": process.memory_percent()  # Memory usage as percentage
    }

def _admin_actions_enabled() -> bool:
    """Destructive/admin diagnostics actions are opt-in via env flag."""
    import os
    from app.config import Config
    return Config.DEBUG or os.getenv("SOLECO_ENABLE_ADMIN_ENDPOINTS", "").lower() in ("1", "true", "yes")


@router.get("/database")
async def get_database_diagnostics() -> Dict[str, Any]:
    """
    Get database diagnostics (read-only).

    Returns:
        Database diagnostics
    """
    logger = logging.getLogger("app.routers.diagnostics")
    logger.info("Getting database diagnostics")

    return export_database_stats()


@router.post("/database/cleanup",
             dependencies=[Depends(create_rate_limiter(times=2, seconds=60))])
async def post_database_cleanup() -> Dict[str, Any]:
    """
    Clean up old records from the database.

    This is a destructive action and is disabled unless the app is in
    DEBUG mode or SOLECO_ENABLE_ADMIN_ENDPOINTS is set. It was moved off
    the GET route: a state-changing operation on a GET is triggerable by
    any cross-origin page load, with no way to require a header.
    """
    if not _admin_actions_enabled():
        raise HTTPException(
            status_code=403,
            detail="Database cleanup is disabled. Set SOLECO_ENABLE_ADMIN_ENDPOINTS=1 (or DEBUG=true) to enable it."
        )
    logger = logging.getLogger("app.routers.diagnostics")
    logger.info("Cleaning up database via admin endpoint")
    return {"cleanup_result": cleanup_database()}
