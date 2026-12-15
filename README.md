<div align="center">

```
▀█▀ █▄▄ █▀█ ▄▀█ █▀█ █▀▄
 █  █▄█ █▄█ █▀█ █▀▄ █▄▀
```

**Terminal Project Monitor**

Keyboard-driven TUI dashboard for your dev workspace.

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey)]()

</div>

---

Tboard scans a workspace directory and shows every project at a glance:
tech stack, git status, disk usage, last modified, and
[graphify](https://github.com/user/graphify) knowledge-graph state — all in
one terminal window.

## Quick Start

```bash
# install
pip install .

# run (scans current directory)
tboard

# run against a specific workspace
tboard ~/Projects
```

## Features

- **Project scanner** — auto-detects Node.js, Python, .NET, Docker, Rust, Go, Java, Obsidian, and HTML projects
- **Git status** — branch, dirty/clean, ahead/behind remote
- **Graphify status** — knowledge-graph node counts per project
- **Disk usage** — per-project size at a glance
- **Interactive** — sort, search, filter, create, clone, and clean from the keyboard
- **Animated splash** — ASCII art intro on launch
- **Cross-platform** — Linux, macOS, Windows
- **Minimal deps** — just [Textual](https://github.com/Textualize/textual) ≥ 0.80.0

## Usage

```
tboard [PATH] [--skip DIRS] [--version]
```

| Argument | Description |
|---|---|
| `PATH` | Workspace directory to scan (default: cwd or `TBOARD_ROOT`) |
| `--skip DIRS` | Comma-separated directory names to skip (or `TBOARD_SKIP`) |
| `--version`, `-V` | Print version and exit |

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `r` | Refresh scan |
| `/` | Focus search |
| `s` | Cycle sort — name → size → modified → graph nodes |
| `n` | Create new project (empty / Node.js / Python / .NET templates) |
| `c` | Clone a git repo into the workspace |
| `d` | Clean caches for the selected project |
| `D` | Clean **all** project caches (with confirmation) |
| `f` | Fetch all git repos |
| `q` | Quit |

## Configuration

Tboard reads two environment variables so you don't have to pass flags every time:

| Variable | Purpose | Example |
|---|---|---|
| `TBOARD_ROOT` | Default workspace path | `export TBOARD_ROOT=~/Projects` |
| `TBOARD_SKIP` | Directories to skip (comma-separated) | `export TBOARD_SKIP=node_modules,.venv,vendor` |

CLI flags override environment variables when both are set.

## Install

```bash
# from source
pip install .

# editable / dev mode
pip install -e .

# from git (once published)
pip install git+https://github.com/manaphassan/tboard.git

# recommended — isolated install with pipx
pipx install .
```

**Requirements:** Python 3.9+

## Project Structure

```
tboard/
├── pyproject.toml
├── README.md
├── LICENSE
└── src/tboard/
    ├── __init__.py
    ├── __main__.py      # python -m tboard entry point
    ├── app.py           # Textual TUI + animated splash
    └── scan.py          # Cross-platform project scanner
```

## License

[MIT](LICENSE)
