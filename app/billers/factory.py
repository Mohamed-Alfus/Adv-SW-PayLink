"""Factory that returns the right BillerAdapter for a biller (Factory pattern)."""

from collections.abc import Callable

from app.billers.base import BillerAdapter


class UnknownBiller(Exception):
    pass


class BillerAdapterFactory:
    def __init__(self) -> None:
        self._builders: dict[str, Callable[[], BillerAdapter]] = {}

    def register(self, biller_name: str, builder: Callable[[], BillerAdapter]) -> None:
        self._builders[biller_name] = builder

    def for_biller(self, biller_name: str) -> BillerAdapter:
        try:
            return self._builders[biller_name]()
        except KeyError:
            raise UnknownBiller(f"No adapter registered for biller '{biller_name}'") from None
