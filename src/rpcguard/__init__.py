"""gRPC method authorisation.

Stages pass plain dicts.  These shapes are the frozen contract:

    Record = {"id": int, "stamp": int, "caller": str, "service": str,
              "verb": str, "method": str, "claims": str, "deadline": int,
              "exposure": int}
    Hit    = {"id": int, "stamp": int, "caller": str, "service": str,
              "verb": str, "exposure": int}
    Spec   = {"service": str, "min_exposure": int, "take": int}

``service`` is the middle segment of a method path.  ``exposure`` grows with the
verb the caller invoked, a token that arrives without an audience, one without
an expiry, a write or admin claim, a deadline that leaves the gateway waiting
and a caller parked in the system namespace.

Every stage charges abstract units for the items it touches.  A caller may hand
in a :class:`Budget`; without one the stage charges a throw-away Budget, so
accounting never survives a call and two runs of the same batch read the same."""

from __future__ import annotations

__all__ = ["Budget", "__version__"]

__version__ = "1"


class Budget:
    """Accumulates abstract work units for the stages that touch items."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def spend(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def clear(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Budget(units=%d)" % self.units
