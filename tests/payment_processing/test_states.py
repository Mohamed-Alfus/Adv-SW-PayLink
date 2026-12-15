

from app.payment_processing.states import (
    Completed,
    Failed,
    FundsHeld,
    Initiated,
    Refunded,
    Rejected,
    SentToBiller,
    Unknown,
)


def test_initiated_can_move_to_funds_held():
    assert Initiated().can_transition_to(FundsHeld())


def test_initiated_can_be_rejected():
    assert Initiated().can_transition_to(Rejected())


def test_funds_held_can_move_to_sent_to_biller():
    assert FundsHeld().can_transition_to(SentToBiller())


def test_sent_to_biller_can_be_completed():
    assert SentToBiller().can_transition_to(Completed())


def test_sent_to_biller_can_be_failed():
    assert SentToBiller().can_transition_to(Failed())


def test_sent_to_biller_can_be_unknown():
    assert SentToBiller().can_transition_to(Unknown())


def test_unknown_can_be_completed():
    assert Unknown().can_transition_to(Completed())


def test_unknown_can_be_failed():
    assert Unknown().can_transition_to(Failed())


def test_failed_can_be_refunded():
    assert Failed().can_transition_to(Refunded())


def test_completed_cannot_change_state():
    assert not Completed().can_transition_to(Failed())


def test_rejected_cannot_change_state():
    assert not Rejected().can_transition_to(FundsHeld())


def test_refunded_cannot_change_state():
    assert not Refunded().can_transition_to(Completed())
