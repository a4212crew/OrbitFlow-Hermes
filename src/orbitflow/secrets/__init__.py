"""Exact-selector, memory-only integration credential contracts."""
from dataclasses import dataclass, field
import re
from typing import Protocol


class SecretError(Exception):
    """A fixed, sanitized provider failure; never wrap backend exception text."""


@dataclass(frozen=True)
class SecretSelector:
    name: str | None = None
    secret_id: str | None = None

    def __post_init__(self):
        if (self.name is None) == (self.secret_id is None):
            raise SecretError('Invalid secret selector')
        if self.name is not None and (not isinstance(self.name, str) or not self.name
                or any(ord(c) < 32 or ord(c) == 127 for c in self.name)):
            raise SecretError('Invalid secret selector')
        if self.secret_id is not None and (not isinstance(self.secret_id, str)
                or not re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', self.secret_id)
                or self.secret_id == '00000000-0000-0000-0000-000000000000'):
            raise SecretError('Invalid secret selector')


class SecretValue:
    __slots__ = ('__value',)

    def __init__(self, value: str):
        if not isinstance(value, str) or not value:
            raise SecretError('Empty secret value')
        self.__value = value

    def reveal(self) -> str:
        return self.__value

    def __repr__(self):
        return '<SecretValue redacted>'

    __str__ = __repr__

    def __reduce_ex__(self, protocol):
        raise TypeError('Secret values cannot be serialized')


class SecretsProvider(Protocol):
    def get_secret(self, selector: SecretSelector) -> SecretValue: ...


@dataclass(frozen=True)
class Registration:
    integration: str
    selector: SecretSelector
    provider: SecretsProvider = field(repr=False, compare=False)

    def retrieve(self) -> SecretValue:
        try:
            value = self.provider.get_secret(self.selector)
            if not isinstance(value, SecretValue):
                raise SecretError('Invalid provider result')
            return value
        except Exception:
            raise SecretError('Registered secret retrieval failed') from None
