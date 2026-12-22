"""Stage 1 rules for new two-pack events. No I/O or random draws.

The caller supplies a committed draw and stable IDs, and scopes the roster
history to one event and one player. Existing shared-copy events stay separate.
"""
from dataclasses import dataclass, replace
from datetime import datetime


@dataclass(frozen=True)
class Assignment:
    team: str
    at: datetime
    order: int  # Server ordering for actions with the same timestamp.


@dataclass(frozen=True)
class Award:
    event: str
    rule: str
    source: str
    drop_id: str
    player: str
    earned: datetime
    approved: datetime
    order: int
    personal_pack: str
    team_pack: str
    designs: tuple[str, ...]
    opened: datetime | None = None
    reversed_at: datetime | None = None

    def __post_init__(self):
        if self.personal_pack == self.team_pack or not self.designs:
            raise ValueError("A draw needs distinct pack IDs and at least one card")
        if self.earned > self.approved:
            raise ValueError("Approval predates the drop")

    def copies(self, pack):
        """Stable slot identities preserve duplicate designs in the same roll."""
        if pack not in (self.personal_pack, self.team_pack):
            raise ValueError("Unknown pack")
        return tuple((f"{pack}/{slot}", design) for slot, design in enumerate(self.designs))

    def team_destination(self, assignments: list[Assignment]):
        """Return the eligible team, or None for held or retired credit.

        First assignment releases unassigned awards. Each transfer starts a
        new eligibility window, even on return to a previous team.
        """
        if not assignments:
            return None
        latest = max(assignments, key=lambda a: (a.at, a.order))
        if len(assignments) > 1 and (self.earned, self.order) <= (latest.at, latest.order):
            return None
        return latest.team

    def open_personal(self, actor: str, at: datetime):
        if actor != self.player:
            raise PermissionError("Only the player may open their pack")
        if self.reversed_at or at < self.approved:
            raise ValueError("Pack unavailable")
        return self if self.opened else replace(self, opened=at)

    def reverse(self, at: datetime):
        if at < self.approved:
            raise ValueError("Reversal predates approval")
        return self if self.reversed_at else replace(self, reversed_at=at)

    def holdings(self, assignments: list[Assignment]):
        """Initial credit only, before any subsequent trades or reforges."""
        if self.reversed_at:
            return (), None, ()
        team = self.team_destination(assignments)
        personal = self.copies(self.personal_pack) if self.opened else ()
        return personal, team, self.copies(self.team_pack) if team else ()
