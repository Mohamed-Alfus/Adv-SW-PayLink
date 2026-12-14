
class PaymentState:
    name = "Unknown"
    allowed_transitions = ()

    def can_transition_to(self, new_state):
        return new_state.name in self.allowed_transitions


class Initiated(PaymentState):
    name = "Initiated"
    allowed_transitions = ("FundsHeld", "Rejected")


class FundsHeld(PaymentState):
    name = "FundsHeld"
    allowed_transitions = ("SentToBiller",)


class SentToBiller(PaymentState):
    name = "SentToBiller"
    allowed_transitions = ("Completed", "Failed", "Unknown")


class Completed(PaymentState):
    name = "Completed"


class Failed(PaymentState):
    name = "Failed"
    allowed_transitions = ("Refunded",)


class Unknown(PaymentState):
    name = "Unknown"
    allowed_transitions = ("Completed", "Failed")


class Rejected(PaymentState):
    name = "Rejected"


class Refunded(PaymentState):
    name = "Refunded"


STATES = {
    state.name: state
    for state in [
        Initiated(),
        FundsHeld(),
        SentToBiller(),
        Completed(),
        Failed(),
        Unknown(),
        Rejected(),
        Refunded(),
    ]
}


def get_state(name):
    if name not in STATES:
        raise ValueError(f"Unknown payment state: {name}")
    return STATES[name]
