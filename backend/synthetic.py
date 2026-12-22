"""Shared validation for local fixtures only."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.draws import STANDARD_V1


class SyntheticDrop(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: Literal["fixture"]
    sourceId: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    characterId: str = Field(pattern=r"^(character-[ab]|[a-f0-9]{32})$")
    itemId: str = Field(pattern=r"^(synthetic-unique|[1-9][0-9]*)$")
    quantity: int = Field(gt=0)
    encounter: Literal["TzKal-Zuk"]
    occurredAt: str
    receivedAt: str


def validate_drop(data):
    drop = SyntheticDrop.model_validate(data)
    for value in (drop.occurredAt, drop.receivedAt):
        stamp = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        if value != stamp.isoformat() + "Z":
            raise ValueError("Expected a zero-padded UTC timestamp in seconds")
    if drop.receivedAt < drop.occurredAt:
        raise ValueError("Receipt predates drop")
    return drop.model_dump()


def award(store, drop, *, event=None, db=None):
    rule = STANDARD_V1 if drop["itemId"] == "synthetic-unique" else "mapped-v1"
    return store.accept(drop, evidence="synthetic", rule=rule, event=event, transaction=db)
