"""Dependency injection: LabGale owns its Mongo client and its lifecycle."""

from collections.abc import Callable
from typing import Any

from ..config import Settings


class MongoConnection:
    def __init__(self, settings: Settings, client_provider: Callable[[], Any]):
        if client_provider is None:
            raise ValueError("È richiesto un provider MongoDB gestito da LabGale")
        self.settings = settings
        self._client_provider = client_provider

    @classmethod
    def from_labgale(cls, settings: Settings | None = None) -> MongoConnection:
        # Import deferred: standalone core remains importable without LabGale.
        from database.client import get_local_client

        return cls(settings or Settings(), get_local_client)

    def database(self) -> Any:
        return self._client_provider()[self.settings.database_name]

    def close(self) -> None:
        """The injected client belongs to LabGale; never close it here."""
