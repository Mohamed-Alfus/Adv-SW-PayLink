from app.billers.config import SERVICE_ROUTES, BillerSettings
from app.billers.gateway import BillerGateway
from app.billers.registry import build_default_factory
from app.billers.wiring import build_biller_from_env


def test_default_factory_knows_the_three_live_billers() -> None:
    factory = build_default_factory(BillerSettings())
    for name in ("ElectroCo", "AquaCo", "TopUpNet"):
        assert factory.for_biller(name) is not None


def test_every_route_points_to_a_registered_biller() -> None:
    factory = build_default_factory(BillerSettings())
    for biller_name in SERVICE_ROUTES.values():
        assert factory.for_biller(biller_name) is not None


def test_settings_are_read_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("AQUACO_URL", "http://aquaco-mock:9002")
    monkeypatch.setenv("BILLER_TIMEOUT_SECONDS", "7")
    settings = BillerSettings.from_env()
    assert settings.aquaco_url == "http://aquaco-mock:9002"
    assert settings.timeout_seconds == 7.0


def test_memory_mode_uses_no_gateway(monkeypatch) -> None:
    monkeypatch.delenv("BILLER_MODE", raising=False)
    assert build_biller_from_env() is None


def test_live_mode_builds_the_gateway(monkeypatch) -> None:
    monkeypatch.setenv("BILLER_MODE", "live")
    assert isinstance(build_biller_from_env(), BillerGateway)
