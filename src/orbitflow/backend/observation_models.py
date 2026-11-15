"""Persistence envelopes around existing normalized capability models."""
from dataclasses import dataclass

from orbitflow.capabilities.mac import MacEntry


@dataclass(frozen=True)
class MacGroup:
    """All entries for one exact normalized MAC; duplicates remain observations."""
    mac: str
    entries: tuple[MacEntry,...]


@dataclass(frozen=True)
class VlanMacGroup(MacGroup):
    """Entries proven by normalized enrichment to belong to one VLAN view."""
    vlan: int
