"""Chooses the biller used by the app: the in-memory MockBiller or the real adapters."""

import os

from app.billers.config import SERVICE_ROUTES, BillerSettings
from app.billers.gateway import BillerGateway
from app.billers.registry import build_default_factory


def build_biller_from_env() -> BillerGateway | None:
    """BILLER_MODE=live uses the adapters and the mock biller servers; otherwise None."""
    if os.getenv("BILLER_MODE", "memory") != "live":
        return None
    return BillerGateway(build_default_factory(BillerSettings.from_env()), SERVICE_ROUTES)
