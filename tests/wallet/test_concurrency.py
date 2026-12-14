import threading
import time
from decimal import Decimal

from app.wallet.ledger import InsufficientFunds, Wallet


def test_two_simultaneous_holds_only_one_succeeds(monkeypatch):
    """Hard case 4: the balance covers only one of two payments at the same moment."""
    original = Wallet.available

    def slow_available(self):
        value = original.fget(self)
        time.sleep(0.05)  # widen the race window so the bug shows every time
        return value

    monkeypatch.setattr(Wallet, "available", property(slow_available))

    wallet = Wallet(wallet_id="w1")
    wallet.top_up(Decimal("400.00"), reference="topup-1")

    results = []
    barrier = threading.Barrier(2)

    def pay(payment_id):
        barrier.wait()
        try:
            wallet.hold(Decimal("352.50"), payment_id=payment_id)
            results.append("held")
        except InsufficientFunds:
            results.append("rejected")

    threads = [threading.Thread(target=pay, args=(f"p{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    monkeypatch.undo()
    assert sorted(results) == ["held", "rejected"]
    assert wallet.available == Decimal("47.50")
    assert wallet.held == Decimal("352.50")