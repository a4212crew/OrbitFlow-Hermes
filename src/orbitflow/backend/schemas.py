"""Typed saved-observation HTTP contracts derived from normalized models."""
from dataclasses import MISSING, fields
from datetime import datetime
from typing import Generic, TypeVar, get_type_hints, Literal

from pydantic import BaseModel, ConfigDict, create_model

from orbitflow.models import InterfaceRecord, InterfaceVlanObservation
from .observation_models import MacGroup,VlanMacGroup


class Provenance(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_run_id: str
    observed_at: datetime


def _saved_model(name, normalized):
    hints = get_type_hints(normalized)
    definitions = {}
    for field in fields(normalized):
        default = ... if field.default is MISSING else field.default
        definitions[field.name] = (hints[field.name], default)
    return create_model(name, __base__=Provenance, **definitions)


SavedInterface = _saved_model('SavedInterface', InterfaceRecord)
SavedForwarding = _saved_model('SavedForwarding', InterfaceVlanObservation)
SavedMac = _saved_model('SavedMac', MacGroup)
SavedVlanMac = _saved_model('SavedVlanMac', VlanMacGroup)


class SavedVlanObject(Provenance):
    object_type: str
    object_id: str
    name: str
    vlan_ids: tuple[int, ...]
    bridge_domain_id: str


class SavedScope(BaseModel):
    scope: str | None
    observed_at: datetime
    source_run_id: str
    complete_for_scope: bool


class SavedAttempt(BaseModel):
    scope: str | None
    attempted_at: datetime
    status: Literal['published', 'failed', 'incomplete', 'superseded']


Record = TypeVar('Record')


class SavedObservation(BaseModel, Generic[Record]):
    data_available: bool
    items: list[Record]
    scopes: list[SavedScope]
    attempts: list[SavedAttempt]


class MacMetadata(Provenance):
    scope: str | None
    table_total: int
    selection_total: int
    scoped_totals: list[tuple[str,int]]
    source: str


class SavedMacObservation(SavedObservation[SavedMac]):
    model_config=ConfigDict(extra='forbid')
    metadata: list[MacMetadata]


class SavedVlanMacObservation(SavedObservation[SavedVlanMac]):
    model_config=ConfigDict(extra='forbid')
    vlan: int
    metadata: list[MacMetadata]
