from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_name: str = "Laboratorio"
