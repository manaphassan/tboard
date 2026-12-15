#!/usr/bin/env bash
# Tboard installer — run: bash install.sh
set -e

BOLD='\033[1m'
CYAN='\033[36m'
GREEN='\033[32m'
RED='\033[31m'
DIM='\033[2m'
RESET='\033[0m'

echo ""
echo -e "${CYAN}${BOLD}  ▀█▀ █▄▄ █▀█ ▄▀█ █▀█ █▀▄${RESET}"
echo -e "${CYAN}${BOLD}   █  █▄█ █▄█ █▀█ █▀▄ █▄▀${RESET}"
echo ""
echo -e "  ${BOLD}Terminal Project Monitor${RESET}"
echo -e "  ${DIM}Cross-platform · Keyboard-driven · Zero config${RESET}"
echo ""

# ── Check Python ───────────────────────────────────────

PY=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        ver=$("$cmd" -c "import sys; v=sys.version_info; print(f'{v.major}.{v.minor}')" 2>/dev/null)
        major=$("$cmd" -c "import sys; print(sys.version_info.major)" 2>/dev/null)
        minor=$("$cmd" -c "import sys; print(sys.version_info.minor)" 2>/dev/null)
        if [ "$major" -ge 3 ] && [ "$minor" -ge 9 ] 2>/dev/null; then
            PY="$cmd"
            break
        fi
    fi
done

if [ -z "$PY" ]; then
    echo -e "  ${RED}✗ Python 3.9+ not found${RESET}"
    echo "    Install Python from https://python.org"
    exit 1
fi

echo -e "  ${GREEN}✓${RESET} Python ${ver} found  ${DIM}($(command -v "$PY"))${RESET}"

# ── Check pip ──────────────────────────────────────────

if ! "$PY" -m pip --version &>/dev/null; then
    echo -e "  ${RED}✗ pip not found${RESET}"
    echo "    Run: $PY -m ensurepip --default-pip"
    exit 1
fi

echo -e "  ${GREEN}✓${RESET} pip available"

# ── Check git ──────────────────────────────────────────

if command -v git &>/dev/null; then
    echo -e "  ${GREEN}✓${RESET} git available  ${DIM}(optional, needed for git features)${RESET}"
else
    echo -e "  ${DIM}  git not found (optional — git features will be disabled)${RESET}"
fi

# ── Detect install source ─────────────────────────────

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/pyproject.toml" ]; then
    INSTALL_FROM="$SCRIPT_DIR"
    echo ""
    echo -e "  ${DIM}Install from: ${INSTALL_FROM}${RESET}"
else
    echo -e "  ${RED}✗ pyproject.toml not found in script directory${RESET}"
    echo "    Run this script from the tboard project root."
    exit 1
fi

# ── Prompt ─────────────────────────────────────────────

echo ""
printf "  Install tboard? [y/N] "
read -r answer
echo ""

case "$answer" in
    [yY]|[yY][eE][sS])
        ;;
    *)
        echo -e "  ${DIM}Cancelled.${RESET}"
        exit 0
        ;;
esac

# ── Install ────────────────────────────────────────────

echo -e "  ${DIM}Installing...${RESET}"
echo ""

if "$PY" -m pip install "$INSTALL_FROM" 2>&1 | tail -3; then
    echo ""
    echo -e "  ${GREEN}${BOLD}✓ tboard installed${RESET}"
    echo ""
    echo -e "  ${BOLD}Usage:${RESET}"
    echo "    tboard                          # scan current directory"
    echo "    tboard ~/Projects               # scan a workspace"
    echo "    tboard --skip node_modules .    # skip specific dirs"
    echo "    tboard --help                   # all options"
    echo ""
    echo -e "  ${DIM}Tip: set TBOARD_ROOT=~/Projects in your shell profile${RESET}"
    echo ""
else
    echo ""
    echo -e "  ${RED}✗ Installation failed${RESET}"
    echo "    Try: $PY -m pip install \"$INSTALL_FROM\" --user"
    exit 1
fi
