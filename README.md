# SSH Vault

Secure CLI-based SSH credential manager. Stores usernames, passwords, SSH keys, hosts, and ports in an encrypted local vault — protected by a master password.

```
sshvault list

╭─────────────────────────────────────────────────────────────────────╮
│  Name            Host             Port  Username  Auth   Tags        │
│  prod-web        203.0.113.10     22    deploy    [KEY]  prod,web    │
│  staging-db      10.0.0.50        5432  admin     [PWD]  staging     │
│  home-nas        192.168.1.100    22    kowalski  [KEY]  home        │
╰─────────────────────────────────────────────────────────────────────╯
```

## Security

| Layer | Implementation |
|---|---|
| Encryption | Fernet — AES-128-CBC + HMAC-SHA256 (authenticated) |
| Key derivation | PBKDF2-SHA256, 600,000 iterations (OWASP 2023) |
| File permissions | Vault `0600`, vault directory `0700` |
| Temp files | Overwritten with `os.urandom()` before deletion |
| sshpass | Uses `-f <file>` mode — password never appears in process list |
| SSH key passphrase | Injected via `SSH_ASKPASS` — never passed as a CLI argument |

All credentials (passwords and private keys) are stored encrypted inside a single Fernet-encrypted JSON file at `~/.sshvault/vault.enc`. Nothing is stored in plaintext.

## Requirements

- Python 3.9 or newer
- macOS, Linux, or any Unix-like OS

## Install

### One-liner (recommended)

```bash
curl -sSf https://raw.githubusercontent.com/Chocopediaa/sshvault/main/install.sh | bash
```

Then add `~/.local/bin` to your PATH if it is not already there:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
# or for bash:
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
```

### Manual install from source

```bash
git clone git@github.com:Chocopediaa/sshvault.git
cd sshvault
bash install.sh
```

### Supported platforms

| OS | Package manager used |
|---|---|
| macOS | Homebrew |
| Debian / Ubuntu | apt |
| Fedora / RHEL / CentOS / Rocky / AlmaLinux | dnf / yum |
| Arch Linux | pacman |
| Alpine Linux | apk |
| openSUSE | zypper |

## Uninstall

```bash
bash install.sh --uninstall
```

> Your vault data at `~/.sshvault` is **not** removed automatically. Delete it manually if no longer needed:
> ```bash
> rm -rf ~/.sshvault
> ```

## Quick Start

```bash
# 1. Initialize the vault (first time only)
sshvault init

# 2. Add an SSH entry
sshvault add

# 3. Connect
sshvault connect prod-web
```

## Commands

```
sshvault init                 Initialize a new encrypted vault
sshvault add                  Add a new SSH entry (interactive)
sshvault list                 List all entries
sshvault search <query>       Search by name, host, username, or tags
sshvault show   <name>        Show entry details
sshvault connect <name>       Open an SSH session
sshvault copy   <name>        Copy password to clipboard
sshvault edit   <name>        Edit an entry
sshvault delete <name>        Delete an entry
sshvault passwd               Change the master password
sshvault export <file.zip>    Export an encrypted backup
sshvault import <file.zip>    Import a backup
```

## Usage Examples

### Add an entry with password authentication

```
$ sshvault add
Name / alias: prod-web
Host (IP or hostname): 203.0.113.10
Port [22]:
Username: deploy
Authentication type:
  1. Password
  2. SSH Key
Choice [1]: 1
Password:
Description (optional): Production web server
Tags, comma-separated (optional): prod,web

Entry 'prod-web' added.
```

### Add an entry with SSH key authentication

```
$ sshvault add
Name / alias: home-nas
Host (IP or hostname): 192.168.1.100
Port [22]:
Username: kowalski
Authentication type:
  1. Password
  2. SSH Key
Choice [1]: 2
SSH private key file path (press Enter to paste content instead): /home/kowalski/.ssh/id_ed25519
Key passphrase (leave blank if none):
Description (optional): Home NAS
Tags, comma-separated (optional): home

Entry 'home-nas' added.
```

### Connect to a host

```bash
sshvault connect prod-web
# Connecting: ssh -p 22 deploy@203.0.113.10
```

For password-based entries, install `sshpass` to auto-fill the password:

```bash
# macOS
brew install hudochenkov/sshpass/sshpass

# Debian / Ubuntu
sudo apt install sshpass

# Fedora / RHEL
sudo dnf install sshpass
```

### Backup and restore

```bash
# Export encrypted backup
sshvault export ~/backup.zip

# Restore on another machine
sshvault import ~/backup.zip
```

The backup file is encrypted with your master password — it is safe to copy across machines.

## Vault layout

```
~/.sshvault/           directory mode 0700
├── salt               32-byte random PBKDF2 salt (mode 0600)
├── vault.enc          Fernet-encrypted JSON with all entries (mode 0600)
└── .version           plain-text format version
```

## License

MIT
