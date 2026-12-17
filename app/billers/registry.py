"""Builds the factory with every biller we integrate with.

This is the one place to touch (besides config.py) when a new biller is added.
"""

import httpx

from app.billers.aquaco.adapter import AquaCoAdapter
from app.billers.config import BillerSettings
from app.billers.electroco.adapter import ElectroCoAdapter
from app.billers.factory import BillerAdapterFactory
from app.billers.topupnet.adapter import TopUpNetAdapter


def _client(base_url: str, settings: BillerSettings) -> httpx.Client:
    return httpx.Client(base_url=base_url, timeout=settings.timeout_seconds)


def build_default_factory(settings: BillerSettings) -> BillerAdapterFactory:
    factory = BillerAdapterFactory()

    electroco = ElectroCoAdapter(
        client=_client(settings.electroco_url, settings), secret=settings.electroco_secret
    )
    aquaco = AquaCoAdapter(client=_client(settings.aquaco_url, settings))
    topupnet = TopUpNetAdapter(
        client=_client(settings.topupnet_url, settings), callback_url=settings.callback_url
    )

    factory.register("ElectroCo", lambda: electroco)
    factory.register("AquaCo", lambda: aquaco)
    factory.register("TopUpNet", lambda: topupnet)
    return factory
