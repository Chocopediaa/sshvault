from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, List


class AuthType:
    PASSWORD = "password"
    KEY = "key"


@dataclass
class SSHEntry:
    name: str
    host: str
    username: str
    auth_type: str          # AuthType.PASSWORD or AuthType.KEY
    port: int = 22
    password: Optional[str] = None
    private_key: Optional[str] = None          # PEM content stored encrypted in vault
    private_key_passphrase: Optional[str] = None
    description: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "host": self.host,
            "username": self.username,
            "auth_type": self.auth_type,
            "port": self.port,
            "password": self.password,
            "private_key": self.private_key,
            "private_key_passphrase": self.private_key_passphrase,
            "description": self.description,
            "tags": self.tags,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SSHEntry":
        return cls(
            name=data["name"],
            host=data["host"],
            username=data["username"],
            auth_type=data["auth_type"],
            port=data.get("port", 22),
            password=data.get("password"),
            private_key=data.get("private_key"),
            private_key_passphrase=data.get("private_key_passphrase"),
            description=data.get("description"),
            tags=data.get("tags", []),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            updated_at=data.get("updated_at", datetime.now(timezone.utc).isoformat()),
        )
