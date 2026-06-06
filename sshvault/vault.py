"""
Vault storage manager.

Disk layout:
  ~/.sshvault/
  ├── salt        32 random bytes; input to PBKDF2 — not secret, standard practice
  ├── vault.enc   Fernet-encrypted JSON containing all entries (mode 0600)
  └── .version    plain-text format version

The entire JSON payload (all entries including passwords/keys) is encrypted as a
single Fernet token.  The vault directory itself is mode 0700.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .crypto import derive_key, encrypt, decrypt, generate_salt, WrongPasswordError
from .models import SSHEntry

VAULT_DIR = Path.home() / ".sshvault"
SALT_FILE = VAULT_DIR / "salt"
VAULT_FILE = VAULT_DIR / "vault.enc"
VERSION_FILE = VAULT_DIR / ".version"
VAULT_VERSION = 1


class VaultError(Exception):
    pass


class VaultNotInitializedError(VaultError):
    pass


class EntryNotFoundError(VaultError):
    pass


class EntryExistsError(VaultError):
    pass


class Vault:
    def __init__(self) -> None:
        self._key: Optional[bytes] = None
        self._data: Dict = {}
        self._unlocked = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def is_initialized(self) -> bool:
        return VAULT_FILE.exists() and SALT_FILE.exists()

    def init(self, master_password: str) -> None:
        if self.is_initialized():
            raise VaultError("Vault already initialized")

        VAULT_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)

        salt = generate_salt()
        SALT_FILE.write_bytes(salt)
        SALT_FILE.chmod(0o600)

        VERSION_FILE.write_text(str(VAULT_VERSION))

        key = derive_key(master_password, salt)
        empty = {"version": VAULT_VERSION, "entries": {}}
        VAULT_FILE.write_bytes(encrypt(json.dumps(empty).encode(), key))
        VAULT_FILE.chmod(0o600)

        self._key = key
        self._data = empty
        self._unlocked = True

    def unlock(self, master_password: str) -> None:
        if not self.is_initialized():
            raise VaultNotInitializedError(
                "Vault not initialized. Run 'sshvault init' first."
            )

        salt = SALT_FILE.read_bytes()
        key = derive_key(master_password, salt)

        # decrypt() raises WrongPasswordError on bad password or tampered data
        raw = decrypt(VAULT_FILE.read_bytes(), key)
        self._data = json.loads(raw.decode())
        self._key = key
        self._unlocked = True

    def _save(self) -> None:
        assert self._unlocked and self._key, "Vault must be unlocked before saving"
        VAULT_FILE.write_bytes(encrypt(json.dumps(self._data).encode(), self._key))
        VAULT_FILE.chmod(0o600)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def list_entries(self) -> List[SSHEntry]:
        return [SSHEntry.from_dict(e) for e in self._data["entries"].values()]

    def get_entry(self, name: str) -> SSHEntry:
        if name not in self._data["entries"]:
            raise EntryNotFoundError(f"Entry '{name}' not found")
        return SSHEntry.from_dict(self._data["entries"][name])

    def add_entry(self, entry: SSHEntry) -> None:
        if entry.name in self._data["entries"]:
            raise EntryExistsError(f"Entry '{entry.name}' already exists")
        self._data["entries"][entry.name] = entry.to_dict()
        self._save()

    def update_entry(self, entry: SSHEntry) -> None:
        if entry.name not in self._data["entries"]:
            raise EntryNotFoundError(f"Entry '{entry.name}' not found")
        entry.updated_at = datetime.now(timezone.utc).isoformat()
        self._data["entries"][entry.name] = entry.to_dict()
        self._save()

    def delete_entry(self, name: str) -> None:
        if name not in self._data["entries"]:
            raise EntryNotFoundError(f"Entry '{name}' not found")
        del self._data["entries"][name]
        self._save()

    def rename_entry(self, old_name: str, new_name: str) -> None:
        if old_name not in self._data["entries"]:
            raise EntryNotFoundError(f"Entry '{old_name}' not found")
        if new_name in self._data["entries"]:
            raise EntryExistsError(f"Entry '{new_name}' already exists")
        entry_dict = self._data["entries"].pop(old_name)
        entry_dict["name"] = new_name
        self._data["entries"][new_name] = entry_dict
        self._save()

    # ------------------------------------------------------------------
    # Master password
    # ------------------------------------------------------------------

    def change_password(self, new_password: str) -> None:
        assert self._unlocked, "Vault must be unlocked"
        new_salt = generate_salt()
        SALT_FILE.write_bytes(new_salt)
        SALT_FILE.chmod(0o600)
        self._key = derive_key(new_password, new_salt)
        self._save()

    # ------------------------------------------------------------------
    # Backup / restore
    # ------------------------------------------------------------------

    def export_to(self, output_path: str) -> None:
        import zipfile
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(VAULT_FILE, "vault.enc")
            zf.write(SALT_FILE, "salt")
            zf.write(VERSION_FILE, ".version")
        os.chmod(output_path, 0o600)

    @staticmethod
    def import_from(input_path: str) -> None:
        import zipfile
        VAULT_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        with zipfile.ZipFile(input_path, "r") as zf:
            names = zf.namelist()
            if "vault.enc" not in names or "salt" not in names:
                raise VaultError("Invalid backup file: missing vault.enc or salt")
            zf.extract("vault.enc", VAULT_DIR)
            zf.extract("salt", VAULT_DIR)
            if ".version" in names:
                zf.extract(".version", VAULT_DIR)
        (VAULT_DIR / "vault.enc").chmod(0o600)
        (VAULT_DIR / "salt").chmod(0o600)
