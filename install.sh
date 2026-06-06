#!/usr/bin/env bash
# SSH Vault — Universal installer for Unix / Linux / macOS
#
# Usage (one-liner):
#   curl -sSf https://raw.githubusercontent.com/Chocopediaa/sshvault/main/install.sh | bash
#
# Or with options:
#   bash install.sh [--upgrade] [--uninstall] [--prefix <dir>]
#
# Defaults:
#   venv  →  ~/.local/share/sshvault
#   bin   →  ~/.local/bin/sshvault
#   data  →  ~/.sshvault  (created at first 'sshvault init')

set -euo pipefail

# ── Config ────────────────────────────────────────────────────────────────────
REPO_URL="https://github.com/Chocopediaa/sshvault"
REPO_GIT="git@github.com:Chocopediaa/sshvault.git"
PKG_NAME="sshvault"
VERSION="v1.0.0"

INSTALL_DIR="${SSHVAULT_PREFIX:-$HOME/.local/share/sshvault}"
BIN_DIR="$HOME/.local/bin"
VENV_DIR="$INSTALL_DIR/venv"
MIN_PY_MINOR=9   # Python 3.9+

# ── ANSI colours (disabled when not a tty) ────────────────────────────────────
if [ -t 1 ]; then
    RED='\033[0;31m'; GREEN='\033[0;32m'
    YELLOW='\033[1;33m'; BLUE='\033[0;34m'
    BOLD='\033[1m'; NC='\033[0m'
else
    RED=''; GREEN=''; YELLOW=''; BLUE=''; BOLD=''; NC=''
fi

info()    { echo -e "${BLUE}==>${NC} $*"; }
success() { echo -e "${GREEN}==>${NC} ${BOLD}$*${NC}"; }
warn()    { echo -e "${YELLOW}[!]${NC} $*"; }
die()     { echo -e "${RED}[x]${NC} $*" >&2; exit 1; }
hr()      { echo -e "${BLUE}────────────────────────────────────────────${NC}"; }

# ── Argument parsing ──────────────────────────────────────────────────────────
DO_UPGRADE=false
DO_UNINSTALL=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --upgrade)    DO_UPGRADE=true  ;;
        --uninstall)  DO_UNINSTALL=true ;;
        --prefix)     shift; INSTALL_DIR="$1"; VENV_DIR="$INSTALL_DIR/venv" ;;
        --bin-dir)    shift; BIN_DIR="$1" ;;
        -h|--help)
            echo "Usage: install.sh [--upgrade] [--uninstall] [--prefix DIR] [--bin-dir DIR]"
            exit 0 ;;
        *) die "Unknown argument: $1" ;;
    esac
    shift
done

# ── Uninstall ─────────────────────────────────────────────────────────────────
if $DO_UNINSTALL; then
    info "Uninstalling SSH Vault..."
    rm -f "$BIN_DIR/sshvault"
    rm -rf "$INSTALL_DIR"
    success "SSH Vault uninstalled."
    echo ""
    warn "Your vault data at ~/.sshvault was NOT removed."
    warn "Delete it manually if you no longer need it: rm -rf ~/.sshvault"
    exit 0
fi

# ── Banner ────────────────────────────────────────────────────────────────────
hr
echo -e "  ${BOLD}SSH Vault${NC} — Secure SSH credential manager"
echo -e "  Installer  ${VERSION}"
echo -e "  ${BLUE}${REPO_URL}${NC}"
hr
echo ""

# ── OS detection ──────────────────────────────────────────────────────────────
OS="$(uname -s)"
ARCH="$(uname -m)"
info "Detected OS: $OS / $ARCH"

# ── Python discovery ──────────────────────────────────────────────────────────
find_python() {
    local candidates=(
        python3.13 python3.12 python3.11 python3.10 python3.9 python3 python
    )
    for cmd in "${candidates[@]}"; do
        local py
        py="$(command -v "$cmd" 2>/dev/null)" || continue
        local minor
        minor="$("$py" -c "import sys; print(sys.version_info.minor)" 2>/dev/null)" || continue
        local major
        major="$("$py" -c "import sys; print(sys.version_info.major)" 2>/dev/null)" || continue
        if [[ "$major" -ge 3 && "$minor" -ge $MIN_PY_MINOR ]]; then
            echo "$py"
            return 0
        fi
    done
    return 1
}

install_python_macos() {
    if command -v brew >/dev/null 2>&1; then
        info "Installing Python 3.13 via Homebrew..."
        brew install python@3.13
    else
        die "Homebrew not found. Install it from https://brew.sh then re-run.\n  Or install Python 3.9+ manually."
    fi
}

install_python_linux() {
    if [ -f /etc/debian_version ] || grep -qi 'ubuntu\|debian' /etc/os-release 2>/dev/null; then
        info "Installing Python 3 via apt..."
        sudo apt-get update -qq
        sudo apt-get install -y python3 python3-pip python3-venv
    elif [ -f /etc/fedora-release ] || grep -qi 'fedora\|rhel\|centos\|rocky\|alma' /etc/os-release 2>/dev/null; then
        info "Installing Python 3 via dnf/yum..."
        if command -v dnf >/dev/null 2>&1; then
            sudo dnf install -y python3 python3-pip
        else
            sudo yum install -y python3 python3-pip
        fi
    elif [ -f /etc/arch-release ]; then
        info "Installing Python 3 via pacman..."
        sudo pacman -Sy --noconfirm python python-pip
    elif [ -f /etc/alpine-release ]; then
        info "Installing Python 3 via apk..."
        sudo apk add --no-cache python3 py3-pip
    elif command -v zypper >/dev/null 2>&1; then
        info "Installing Python 3 via zypper (openSUSE)..."
        sudo zypper install -y python3 python3-pip
    elif command -v pkg >/dev/null 2>&1; then
        info "Installing Python 3 via pkg (FreeBSD/NetBSD)..."
        sudo pkg install -y python3 py39-pip
    else
        die "Cannot auto-install Python on this system.\nPlease install Python 3.9+ manually and re-run."
    fi
}

PYTHON=""
if PYTHON="$(find_python)"; then
    PY_VER="$("$PYTHON" --version 2>&1)"
    info "Found $PY_VER at $PYTHON"
else
    warn "Python 3.9+ not found. Attempting to install..."
    if [[ "$OS" == "Darwin" ]]; then
        install_python_macos
    else
        install_python_linux
    fi
    PYTHON="$(find_python)" || die "Python 3.9+ still not found after install attempt."
    info "Using $("$PYTHON" --version) at $PYTHON"
fi

# ── Ensure venv module is available ───────────────────────────────────────────
if ! "$PYTHON" -c "import venv" 2>/dev/null; then
    warn "Python venv module missing. Attempting to install..."
    if [ -f /etc/debian_version ] || grep -qi 'ubuntu\|debian' /etc/os-release 2>/dev/null; then
        PY_VER_SHORT="$("$PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")"
        sudo apt-get install -y "python${PY_VER_SHORT}-venv" || sudo apt-get install -y python3-venv
    fi
    "$PYTHON" -c "import venv" || die "venv module still unavailable."
fi

# ── Upgrade: remove old venv if upgrading ─────────────────────────────────────
if $DO_UPGRADE && [ -d "$VENV_DIR" ]; then
    info "Removing existing installation for upgrade..."
    rm -rf "$VENV_DIR"
fi

# ── Create virtual environment ────────────────────────────────────────────────
if [ ! -d "$VENV_DIR" ]; then
    info "Creating virtual environment at $VENV_DIR ..."
    mkdir -p "$INSTALL_DIR"
    "$PYTHON" -m venv "$VENV_DIR"
fi

VENV_PY="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"

# Upgrade pip inside venv silently
"$VENV_PY" -m pip install -q --upgrade pip

# ── Install SSH Vault ─────────────────────────────────────────────────────────

# Determine install source:
#   1. If we're running from inside the source tree, install from local
#   2. Otherwise, install from GitHub release tarball
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-./install.sh}")" 2>/dev/null && pwd)"

if [ -f "$SCRIPT_DIR/pyproject.toml" ] && grep -q 'name = "sshvault"' "$SCRIPT_DIR/pyproject.toml" 2>/dev/null; then
    info "Installing from local source: $SCRIPT_DIR"
    "$VENV_PIP" install -q "$SCRIPT_DIR"
else
    TARBALL_URL="${REPO_URL}/archive/refs/tags/${VERSION}.tar.gz"
    info "Downloading SSH Vault ${VERSION} from GitHub..."
    if command -v curl >/dev/null 2>&1; then
        "$VENV_PIP" install -q "$TARBALL_URL"
    elif command -v wget >/dev/null 2>&1; then
        TMP_TAR="$(mktemp /tmp/sshvault-XXXXXX.tar.gz)"
        wget -qO "$TMP_TAR" "$TARBALL_URL"
        "$VENV_PIP" install -q "$TMP_TAR"
        rm -f "$TMP_TAR"
    else
        die "Neither curl nor wget found. Install one and re-run."
    fi
fi

# ── Write wrapper script ──────────────────────────────────────────────────────
mkdir -p "$BIN_DIR"
WRAPPER="$BIN_DIR/sshvault"

cat > "$WRAPPER" <<WRAPPER_EOF
#!/usr/bin/env bash
# SSH Vault wrapper — do not edit; managed by installer
exec "${VENV_DIR}/bin/sshvault" "\$@"
WRAPPER_EOF
chmod 755 "$WRAPPER"

# ── PATH check ────────────────────────────────────────────────────────────────
PATH_OK=false
if echo ":${PATH}:" | grep -q ":${BIN_DIR}:"; then
    PATH_OK=true
fi

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
hr
success "SSH Vault ${VERSION} installed successfully!"
hr
echo ""
echo -e "  Venv:    ${BLUE}${VENV_DIR}${NC}"
echo -e "  Binary:  ${BLUE}${WRAPPER}${NC}"
echo ""

if ! $PATH_OK; then
    SHELL_NAME="$(basename "${SHELL:-bash}")"
    RC_FILE="$HOME/.${SHELL_NAME}rc"
    [[ "$SHELL_NAME" == "zsh" ]] && RC_FILE="$HOME/.zshrc"
    [[ "$SHELL_NAME" == "bash" ]] && RC_FILE="$HOME/.bashrc"

    warn "${BIN_DIR} is not in your PATH."
    echo ""
    echo -e "  Add it now by running:"
    echo -e "    ${BOLD}echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ${RC_FILE} && source ${RC_FILE}${NC}"
    echo ""
fi

echo -e "  Quick start:"
echo -e "    ${BOLD}sshvault init${NC}              # initialize vault (first time)"
echo -e "    ${BOLD}sshvault add${NC}               # add an SSH entry"
echo -e "    ${BOLD}sshvault list${NC}              # list all entries"
echo -e "    ${BOLD}sshvault connect <name>${NC}    # open SSH session"
echo ""
echo -e "  Uninstall:"
echo -e "    ${BOLD}bash install.sh --uninstall${NC}"
echo ""
