"""Biller configuration: URLs, timeouts and which biller serves which service.

Adding a biller means: a new adapter folder, one line in registry.py and one line here.
"""

import os
from dataclasses import dataclass

# service_id sent by the payment engine -> biller name registered in the factory
SERVICE_ROUTES: dict[str, str] = {
    "ELECTRICITY": "ElectroCo",
    "WATER": "AquaCo",
    "MOBILE": "TopUpNet",
}


@dataclass(frozen=True)
class BillerSettings:
    electroco_url: str = "http://localhost:9001"
    aquaco_url: str = "http://localhost:9002"
    topupnet_url: str = "http://localhost:9003"
    callback_url: str = "http://localhost:8000/callbacks/topupnet"
    electroco_secret: str = "dev-secret"  # ElectroCo v2 signs every request
    timeout_seconds: float = 10.0  # brief section 2.6: 10 s for live billers

    @classmethod
    def from_env(cls) -> "BillerSettings":
        defaults = cls()
        return cls(
            electroco_url=os.getenv("ELECTROCO_URL", defaults.electroco_url),
            aquaco_url=os.getenv("AQUACO_URL", defaults.aquaco_url),
            topupnet_url=os.getenv("TOPUPNET_URL", defaults.topupnet_url),
            callback_url=os.getenv("TOPUPNET_CALLBACK_URL", defaults.callback_url),
            electroco_secret=os.getenv("ELECTROCO_SECRET", defaults.electroco_secret),
            timeout_seconds=float(os.getenv("BILLER_TIMEOUT_SECONDS", defaults.timeout_seconds)),
        )
