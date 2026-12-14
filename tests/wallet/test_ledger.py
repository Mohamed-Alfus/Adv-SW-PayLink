from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.wallet.ledger import EntryType, InsufficientFunds, Wallet


def funded_wallet(amount: str = "1000.00") -> Wallet:
    wallet = Wallet(wallet_id="w1")
    wallet.top_up(Decimal(amount), reference="topup-1")
    return wallet


def test_new_wallet_has_zero_balances():
    wallet = Wallet(wallet_id="w1")
    assert wallet.available == Decimal("0.00")
    assert wallet.held == Decimal("0.00")


def test_top_up_increases_available_and_writes_one_ledger_entry():
    wallet = Wallet(wallet_id="w1")
    wallet.top_up(Decimal("200.00"), reference="topup-1")
    assert wallet.available == Decimal("200.00")
    assert len(wallet.entries) == 1
    assert wallet.entries[0].entry_type == EntryType.TOPUP
    assert wallet.entries[0].amount == Decimal("200.00")


def test_hold_moves_money_from_available_to_held():
    wallet = funded_wallet("1000.00")
    wallet.hold(Decimal("352.50"), payment_id="p1")
    assert wallet.available == Decimal("647.50")
    assert wallet.held == Decimal("352.50")


def test_release_gives_held_money_back_to_available():
    wallet = funded_wallet("1000.00")
    wallet.hold(Decimal("352.50"), payment_id="p1")
    wallet.release(Decimal("352.50"), payment_id="p1")
    assert wallet.available == Decimal("1000.00")
    assert wallet.held == Decimal("0.00")


def test_charge_spends_the_held_money():
    wallet = funded_wallet("1000.00")
    wallet.hold(Decimal("352.50"), payment_id="p1")
    wallet.charge(Decimal("352.50"), payment_id="p1")
    assert wallet.available == Decimal("647.50")
    assert wallet.held == Decimal("0.00")


def test_hold_above_available_is_refused_and_nothing_changes():
    wallet = funded_wallet("300.00")
    with pytest.raises(InsufficientFunds):
        wallet.hold(Decimal("352.50"), payment_id="p1")
    assert wallet.available == Decimal("300.00")
    assert wallet.held == Decimal("0.00")
    assert len(wallet.entries) == 1


def test_cannot_release_or_charge_more_than_is_held():
    wallet = funded_wallet("1000.00")
    wallet.hold(Decimal("100.00"), payment_id="p1")
    with pytest.raises(InsufficientFunds):
        wallet.release(Decimal("100.01"), payment_id="p1")
    with pytest.raises(InsufficientFunds):
        wallet.charge(Decimal("100.01"), payment_id="p1")
    assert wallet.held == Decimal("100.00")


@pytest.mark.parametrize("bad_amount", [Decimal("0"), Decimal("-5.00")])
def test_amount_must_be_positive(bad_amount):
    wallet = Wallet(wallet_id="w1")
    with pytest.raises(ValueError):
        wallet.top_up(bad_amount, reference="topup-1")


def test_float_amounts_are_rejected():
    wallet = Wallet(wallet_id="w1")
    with pytest.raises(TypeError):
        wallet.top_up(100.0, reference="topup-1")


def test_balances_are_the_sum_of_ledger_entries():
    wallet = funded_wallet("1000.00")
    wallet.hold(Decimal("352.50"), payment_id="p1")
    wallet.charge(Decimal("352.50"), payment_id="p1")
    wallet.hold(Decimal("100.00"), payment_id="p2")
    wallet.release(Decimal("100.00"), payment_id="p2")
    assert wallet.available == sum(e.available_delta for e in wallet.entries)
    assert wallet.held == sum(e.held_delta for e in wallet.entries)
    assert wallet.available == Decimal("647.50")


def test_ledger_entries_cannot_be_edited():
    wallet = funded_wallet("100.00")
    with pytest.raises(FrozenInstanceError):
        wallet.entries[0].amount = Decimal("999.00")
    assert isinstance(wallet.entries, tuple)