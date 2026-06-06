"""
SSH Vault CLI — command definitions.

Commands:
  init             Initialize a new encrypted vault
  add              Add a new SSH entry (interactive)
  list             List all entries
  search <query>   Search by name / host / username / tags
  show   <name>    Show entry details
  connect <name>   Open an SSH session
  copy   <name>    Copy password to clipboard
  edit   <name>    Edit an entry
  delete <name>    Delete an entry
  passwd           Change master password
  export <file>    Export encrypted backup
  import <file>    Import a backup
"""

import getpass
import os
import sys
from pathlib import Path

import click
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .connect import build_command_preview
from .connect import connect as ssh_connect
from .crypto import WrongPasswordError
from .models import AuthType, SSHEntry
from .vault import (
    EntryExistsError,
    EntryNotFoundError,
    Vault,
    VaultError,
    VaultNotInitializedError,
)

console = Console()
vault = Vault()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_password(prompt: str = "Master password") -> str:
    return getpass.getpass(f"{prompt}: ")


def _unlock(prompt: str = "Master password") -> None:
    if not vault.is_initialized():
        console.print(
            "[red]Vault not initialized.[/red] "
            "Run [bold cyan]sshvault init[/bold cyan] first."
        )
        sys.exit(1)
    try:
        vault.unlock(_get_password(prompt))
    except WrongPasswordError:
        console.print("[red]Wrong master password.[/red]")
        sys.exit(1)


def _entry_table(entries: list) -> Table:
    table = Table(box=box.ROUNDED, show_header=True, header_style="bold cyan")
    table.add_column("Name", style="bold white")
    table.add_column("Host")
    table.add_column("Port", justify="center")
    table.add_column("Username")
    table.add_column("Auth", justify="center")
    table.add_column("Tags")
    table.add_column("Description")
    for e in sorted(entries, key=lambda x: x.name):
        auth_label = "[KEY]" if e.auth_type == AuthType.KEY else "[PWD]"
        auth_style = "green" if e.auth_type == AuthType.KEY else "yellow"
        table.add_row(
            e.name,
            e.host,
            str(e.port),
            e.username,
            f"[{auth_style}]{auth_label}[/{auth_style}]",
            ", ".join(e.tags) if e.tags else "",
            e.description or "",
        )
    return table


def _prompt_key_content() -> str:
    """Prompt user to either supply a file path or paste PEM content."""
    key_path = click.prompt(
        "SSH private key file path (press Enter to paste content instead)",
        default="",
        show_default=False,
    )
    if key_path:
        p = Path(key_path).expanduser()
        if not p.exists():
            console.print(f"[red]File not found:[/red] {key_path}")
            sys.exit(1)
        return p.read_text()

    console.print(
        "Paste your private key below. "
        "Type [bold]---END---[/bold] on a new line when done:"
    )
    lines = []
    try:
        while True:
            line = input()
            if line == "---END---":
                break
            lines.append(line)
    except EOFError:
        pass
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------

@click.group()
@click.version_option("1.0.0", prog_name="sshvault")
def cli() -> None:
    """SSH Vault — secure SSH credential manager."""


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------

@cli.command()
def init() -> None:
    """Initialize a new encrypted vault."""
    if vault.is_initialized():
        console.print("[yellow]Vault already initialized.[/yellow]")
        return

    console.print(Panel(
        "A master password protects all your credentials.\n"
        "[red]There is no recovery option if you forget it.[/red]",
        title="[bold]Initialize SSH Vault[/bold]",
        border_style="cyan",
    ))

    pw1 = _get_password("Master password")
    pw2 = _get_password("Confirm password")

    if pw1 != pw2:
        console.print("[red]Passwords do not match.[/red]")
        sys.exit(1)
    if len(pw1) < 8:
        console.print("[red]Password must be at least 8 characters.[/red]")
        sys.exit(1)

    vault.init(pw1)
    console.print(
        f"[green]Vault initialized[/green] at "
        f"[bold]~/.sshvault/[/bold]\n"
        f"Encryption: Fernet (AES-128-CBC + HMAC-SHA256), "
        f"key derived via PBKDF2-SHA256 (600,000 iterations)"
    )


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------

@cli.command()
def add() -> None:
    """Add a new SSH entry."""
    _unlock()

    console.print("[bold]Add SSH Entry[/bold]\n")

    name = click.prompt("Name / alias")
    if not name.strip():
        console.print("[red]Name cannot be empty.[/red]")
        sys.exit(1)

    host = click.prompt("Host (IP or hostname)")
    port = click.prompt("Port", default=22, type=int)
    username = click.prompt("Username")

    console.print("\nAuthentication type:")
    console.print("  [bold]1[/bold]. Password")
    console.print("  [bold]2[/bold]. SSH Key")
    auth_choice = click.prompt("Choice", default="1", type=click.Choice(["1", "2"]))

    password = None
    private_key = None
    private_key_passphrase = None

    if auth_choice == "1":
        auth_type = AuthType.PASSWORD
        password = getpass.getpass("Password: ")
        if not password:
            console.print("[red]Password cannot be empty.[/red]")
            sys.exit(1)
    else:
        auth_type = AuthType.KEY
        private_key = _prompt_key_content()
        if not private_key.strip():
            console.print("[red]Private key cannot be empty.[/red]")
            sys.exit(1)
        raw_pp = getpass.getpass("Key passphrase (leave blank if none): ")
        private_key_passphrase = raw_pp if raw_pp else None

    description = click.prompt("Description (optional)", default="", show_default=False)
    tags_raw = click.prompt("Tags, comma-separated (optional)", default="", show_default=False)
    tags = [t.strip() for t in tags_raw.split(",") if t.strip()]

    entry = SSHEntry(
        name=name.strip(),
        host=host.strip(),
        port=port,
        username=username.strip(),
        auth_type=auth_type,
        password=password,
        private_key=private_key,
        private_key_passphrase=private_key_passphrase,
        description=description.strip() or None,
        tags=tags,
    )

    try:
        vault.add_entry(entry)
        console.print(f"\n[green]Entry '[bold]{name}[/bold]' added.[/green]")
    except EntryExistsError as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------

@cli.command(name="list")
def list_entries() -> None:
    """List all SSH entries."""
    _unlock()

    entries = vault.list_entries()
    if not entries:
        console.print(
            "[yellow]No entries found.[/yellow] "
            "Add one with [bold cyan]sshvault add[/bold cyan]"
        )
        return

    console.print(_entry_table(entries))
    console.print(f"\n[dim]{len(entries)} entry/entries total.[/dim]")


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("query")
def search(query: str) -> None:
    """Search entries by name, host, username, tags, or description."""
    _unlock()

    q = query.lower()
    results = [
        e for e in vault.list_entries()
        if q in e.name.lower()
        or q in e.host.lower()
        or q in e.username.lower()
        or any(q in tag.lower() for tag in e.tags)
        or (e.description and q in e.description.lower())
    ]

    if not results:
        console.print(f"[yellow]No entries matching '[bold]{query}[/bold]'.[/yellow]")
        return

    console.print(_entry_table(results))
    console.print(f"\n[dim]{len(results)} result(s) for '{query}'.[/dim]")


# ---------------------------------------------------------------------------
# show
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("name")
def show(name: str) -> None:
    """Show full details of an SSH entry."""
    _unlock()

    try:
        e = vault.get_entry(name)
    except EntryNotFoundError as err:
        console.print(f"[red]{err}[/red]")
        sys.exit(1)

    auth_label = "SSH Key" if e.auth_type == AuthType.KEY else "Password"
    lines = [
        f"[bold]Host:[/bold]       {e.host}",
        f"[bold]Port:[/bold]       {e.port}",
        f"[bold]Username:[/bold]   {e.username}",
        f"[bold]Auth:[/bold]       {auth_label}",
        f"[bold]SSH command:[/bold] {build_command_preview(e)}",
    ]
    if e.description:
        lines.append(f"[bold]Description:[/bold] {e.description}")
    if e.tags:
        lines.append(f"[bold]Tags:[/bold]       {', '.join(e.tags)}")
    lines += [
        "",
        f"[dim]Created: {e.created_at[:19].replace('T', ' ')} UTC[/dim]",
        f"[dim]Updated: {e.updated_at[:19].replace('T', ' ')} UTC[/dim]",
    ]

    console.print(Panel("\n".join(lines), title=f"[bold]{e.name}[/bold]", border_style="cyan"))

    if click.confirm("\nReveal sensitive data?", default=False):
        if e.auth_type == AuthType.PASSWORD and e.password:
            console.print(f"\n[bold]Password:[/bold] {e.password}")
        elif e.auth_type == AuthType.KEY and e.private_key:
            console.print(f"\n[bold]Private Key:[/bold]\n{e.private_key}")
            if e.private_key_passphrase:
                console.print(f"[bold]Passphrase:[/bold] {e.private_key_passphrase}")


# ---------------------------------------------------------------------------
# connect
# ---------------------------------------------------------------------------

@cli.command(name="connect")
@click.argument("name")
def connect_cmd(name: str) -> None:
    """Open an SSH session using stored credentials."""
    _unlock()

    try:
        entry = vault.get_entry(name)
    except EntryNotFoundError as err:
        console.print(f"[red]{err}[/red]")
        sys.exit(1)

    console.print(
        f"Connecting: [bold cyan]{build_command_preview(entry)}[/bold cyan]"
    )

    try:
        ssh_connect(entry)
    except ValueError as err:
        console.print(f"[red]{err}[/red]")
        sys.exit(1)


# ---------------------------------------------------------------------------
# copy
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("name")
def copy(name: str) -> None:
    """Copy the password to the clipboard."""
    _unlock()

    try:
        entry = vault.get_entry(name)
    except EntryNotFoundError as err:
        console.print(f"[red]{err}[/red]")
        sys.exit(1)

    if entry.auth_type != AuthType.PASSWORD or not entry.password:
        console.print("[yellow]This entry uses SSH key authentication — no password to copy.[/yellow]")
        return

    import subprocess, shutil
    try:
        if sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=entry.password.encode(), check=True)
        elif shutil.which("xclip"):
            subprocess.run(
                ["xclip", "-selection", "clipboard"],
                input=entry.password.encode(), check=True,
            )
        elif shutil.which("xsel"):
            subprocess.run(
                ["xsel", "--clipboard", "--input"],
                input=entry.password.encode(), check=True,
            )
        else:
            console.print("[red]No clipboard tool found (pbcopy / xclip / xsel).[/red]")
            sys.exit(1)
        console.print(f"[green]Password for '[bold]{name}[/bold]' copied to clipboard.[/green]")
        console.print("[yellow dim]Clear your clipboard after use.[/yellow dim]")
    except subprocess.CalledProcessError as err:
        console.print(f"[red]Clipboard error: {err}[/red]")
        sys.exit(1)


# ---------------------------------------------------------------------------
# edit
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("name")
def edit(name: str) -> None:
    """Edit an existing SSH entry."""
    _unlock()

    try:
        entry = vault.get_entry(name)
    except EntryNotFoundError as err:
        console.print(f"[red]{err}[/red]")
        sys.exit(1)

    console.print(f"[bold]Editing '[cyan]{name}[/cyan]'[/bold] — press Enter to keep current value.\n")

    entry.host = click.prompt("Host", default=entry.host)
    entry.port = click.prompt("Port", default=entry.port, type=int)
    entry.username = click.prompt("Username", default=entry.username)
    desc = click.prompt("Description", default=entry.description or "", show_default=bool(entry.description))
    entry.description = desc.strip() or None
    tags_raw = click.prompt("Tags", default=", ".join(entry.tags), show_default=bool(entry.tags))
    entry.tags = [t.strip() for t in tags_raw.split(",") if t.strip()]

    if click.confirm("\nChange authentication method?", default=False):
        console.print("  [bold]1[/bold]. Password")
        console.print("  [bold]2[/bold]. SSH Key")
        auth_choice = click.prompt("Choice", default="1", type=click.Choice(["1", "2"]))

        if auth_choice == "1":
            entry.auth_type = AuthType.PASSWORD
            entry.password = getpass.getpass("New password: ")
            entry.private_key = None
            entry.private_key_passphrase = None
        else:
            entry.auth_type = AuthType.KEY
            entry.private_key = _prompt_key_content()
            if not entry.private_key.strip():
                console.print("[red]Private key cannot be empty.[/red]")
                sys.exit(1)
            raw_pp = getpass.getpass("Key passphrase (blank for none): ")
            entry.private_key_passphrase = raw_pp if raw_pp else None
            entry.password = None
    elif entry.auth_type == AuthType.PASSWORD:
        if click.confirm("Update password?", default=False):
            entry.password = getpass.getpass("New password: ")

    vault.update_entry(entry)
    console.print(f"\n[green]Entry '[bold]{name}[/bold]' updated.[/green]")


# ---------------------------------------------------------------------------
# delete
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("name")
def delete(name: str) -> None:
    """Delete an SSH entry."""
    _unlock()

    try:
        entry = vault.get_entry(name)
    except EntryNotFoundError as err:
        console.print(f"[red]{err}[/red]")
        sys.exit(1)

    console.print(
        f"[yellow]About to delete[/yellow] '[bold]{name}[/bold]' "
        f"({entry.username}@{entry.host})"
    )
    if click.confirm("Confirm delete?", default=False):
        vault.delete_entry(name)
        console.print(f"[green]Entry '[bold]{name}[/bold]' deleted.[/green]")
    else:
        console.print("Cancelled.")


# ---------------------------------------------------------------------------
# passwd
# ---------------------------------------------------------------------------

@cli.command()
def passwd() -> None:
    """Change the vault master password."""
    _unlock("Current master password")

    console.print("[bold]Change Master Password[/bold]")
    pw1 = _get_password("New master password")
    pw2 = _get_password("Confirm new password")

    if pw1 != pw2:
        console.print("[red]Passwords do not match.[/red]")
        sys.exit(1)
    if len(pw1) < 8:
        console.print("[red]Password must be at least 8 characters.[/red]")
        sys.exit(1)

    vault.change_password(pw1)
    console.print("[green]Master password changed. A new salt was generated.[/green]")


# ---------------------------------------------------------------------------
# export / import
# ---------------------------------------------------------------------------

@cli.command(name="export")
@click.argument("output_file")
def export_cmd(output_file: str) -> None:
    """Export an encrypted backup of the vault."""
    _unlock()
    vault.export_to(output_file)
    console.print(
        f"[green]Vault exported to[/green] [bold]{output_file}[/bold]\n"
        "[dim]The backup is encrypted with your master password.[/dim]"
    )


@cli.command(name="import")
@click.argument("input_file")
def import_cmd(input_file: str) -> None:
    """Import a vault backup (replaces the current vault)."""
    if vault.is_initialized():
        console.print("[yellow]Warning: this will replace your current vault.[/yellow]")
        if not click.confirm("Continue?", default=False):
            console.print("Cancelled.")
            return

    try:
        Vault.import_from(input_file)
    except (VaultError, Exception) as err:
        console.print(f"[red]Import failed: {err}[/red]")
        sys.exit(1)

    console.print(
        f"[green]Vault imported from[/green] [bold]{input_file}[/bold]\n"
        "Verify with [bold cyan]sshvault list[/bold cyan]"
    )
