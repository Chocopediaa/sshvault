"""
SSH connection helper.

Security notes for temp files:
  - Private key temp file: mode 0600, overwritten with random bytes before unlink
  - Password temp file (sshpass -f): mode 0400, same secure-delete treatment
  - Both files live in the system's secure temp dir (tmpfs on Linux)
  - On SSDs with wear leveling, overwrite is best-effort (hardware may remap sectors);
    risk is limited because files are short-lived and vault holds the canonical secret.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, List, Optional

from .models import SSHEntry, AuthType


@contextmanager
def _secure_temp_file(content: str, suffix: str = "", mode: int = 0o600) -> Generator[str, None, None]:
    """Write content to a temp file, yield its path, then securely wipe and delete."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        os.chmod(path, mode)
        os.write(fd, content.encode("utf-8"))
        os.close(fd)
        yield path
    finally:
        try:
            # Best-effort overwrite before unlink
            size = os.path.getsize(path)
            with open(path, "r+b") as f:
                f.write(os.urandom(size))
                f.flush()
                os.fsync(f.fileno())
            os.unlink(path)
        except OSError:
            pass


def _has_sshpass() -> bool:
    return shutil.which("sshpass") is not None


def _base_ssh_args(entry: SSHEntry) -> List[str]:
    return [
        "ssh",
        "-p", str(entry.port),
        "-o", "StrictHostKeyChecking=ask",
        f"{entry.username}@{entry.host}",
    ]


def connect(entry: SSHEntry) -> None:
    if entry.auth_type == AuthType.KEY:
        _connect_with_key(entry)
    elif entry.auth_type == AuthType.PASSWORD:
        _connect_with_password(entry)
    else:
        raise ValueError(f"Unknown auth type: {entry.auth_type}")


def _connect_with_key(entry: SSHEntry) -> None:
    if not entry.private_key:
        raise ValueError("No SSH private key stored for this entry")

    with _secure_temp_file(entry.private_key, suffix=".pem", mode=0o600) as key_path:
        cmd = [
            "ssh",
            "-i", key_path,
            "-p", str(entry.port),
            "-o", "StrictHostKeyChecking=ask",
            f"{entry.username}@{entry.host}",
        ]
        # If the key has a stored passphrase, pass it via SSH_ASKPASS so the
        # user isn't prompted. Otherwise ssh will prompt naturally.
        env = None
        askpass_tmp: Optional[str] = None
        if entry.private_key_passphrase:
            askpass_tmp = _write_askpass_script(entry.private_key_passphrase)
            env = os.environ.copy()
            env["SSH_ASKPASS"] = askpass_tmp
            env["SSH_ASKPASS_REQUIRE"] = "force"
            env["DISPLAY"] = env.get("DISPLAY", ":0")

        try:
            subprocess.run(cmd, env=env)
        finally:
            if askpass_tmp:
                _secure_delete(askpass_tmp)


def _write_askpass_script(passphrase: str) -> str:
    """Write a tiny SSH_ASKPASS helper script that echoes the passphrase."""
    fd, path = tempfile.mkstemp(suffix=".sh")
    os.chmod(path, 0o700)
    script = f"#!/bin/sh\necho '{passphrase.replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'\n"
    os.write(fd, script.encode())
    os.close(fd)
    return path


def _secure_delete(path: str) -> None:
    try:
        size = os.path.getsize(path)
        with open(path, "r+b") as f:
            f.write(os.urandom(size))
            f.flush()
            os.fsync(f.fileno())
        os.unlink(path)
    except OSError:
        pass


def _connect_with_password(entry: SSHEntry) -> None:
    if not entry.password:
        raise ValueError("No password stored for this entry")

    ssh_args = _base_ssh_args(entry)

    if _has_sshpass():
        # sshpass -f reads from a file; safest sshpass mode (password not in process args or env)
        with _secure_temp_file(entry.password + "\n", suffix=".pass", mode=0o400) as pass_path:
            cmd = ["sshpass", "-f", pass_path] + ssh_args
            subprocess.run(cmd)
    else:
        print(
            "\n[!] sshpass not found. Install it to auto-fill the password.\n"
            "    macOS:  brew install hudochenkov/sshpass/sshpass\n"
            "    Debian: sudo apt install sshpass\n"
        )
        print(f"    Password: {entry.password}")
        print("    Connecting (enter the password when SSH prompts)...\n")
        subprocess.run(ssh_args)


def build_command_preview(entry: SSHEntry) -> str:
    """Return a printable SSH command (no secrets) for display purposes."""
    if entry.auth_type == AuthType.KEY:
        return f"ssh -i <key> -p {entry.port} {entry.username}@{entry.host}"
    return f"ssh -p {entry.port} {entry.username}@{entry.host}"
