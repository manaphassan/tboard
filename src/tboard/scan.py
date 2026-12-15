"""Cross-platform project scanning for Tboard."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

CLEANABLE = [
    "node_modules", "__pycache__", ".cache", "dist", "build",
    "bin", "obj", ".next", ".nuxt", ".parcel-cache", "venv", ".venv",
]

TECH_LABEL: dict[str, str] = {
    "node": "Node", "python": "Py", "dotnet": ".NET",
    "docker": "Docker", "rust": "Rust", "go": "Go", "java": "Java",
    "obsidian": "Obs", "html": "HTML", "unknown": "?",
}

TECH_STYLE: dict[str, str] = {
    "node": "bold green", "python": "bold dodger_blue2", "dotnet": "bold magenta",
    "docker": "bold cyan", "rust": "bold dark_orange", "go": "bold sky_blue3",
    "java": "bold red", "obsidian": "bold medium_purple", "html": "bold yellow",
    "unknown": "dim",
}


@dataclass
class GitInfo:
    branch: str = "?"
    dirty: bool | None = None
    remote: str | None = None
    ahead: int = 0
    behind: int = 0


@dataclass
class GraphInfo:
    nodes: int = 0


@dataclass
class Project:
    name: str = ""
    path: Path = field(default_factory=Path)
    tech: list[str] = field(default_factory=lambda: ["unknown"])
    git: GitInfo | None = None
    graphify: GraphInfo | None = None
    size: int = 0
    has_node_modules: bool = False
    modified: datetime | None = None


# ── Helpers ────────────────────────────────────────────


def fmt_bytes(b: int) -> str:
    if b <= 0:
        return "-"
    units = ("B", "KB", "MB", "GB", "TB")
    i, v = 0, float(b)
    while v >= 1024 and i < len(units) - 1:
        v /= 1024
        i += 1
    return f"{v:.1f} {units[i]}" if i else f"{int(v)} B"


def time_ago(dt: datetime | None) -> str:
    if not dt:
        return "-"
    s = (datetime.now() - dt).total_seconds()
    if s < 0:
        return "future"
    if s < 60:
        return f"{int(s)}s ago"
    if s < 3600:
        return f"{int(s // 60)}m ago"
    if s < 86400:
        return f"{int(s // 3600)}h ago"
    d = int(s / 86400)
    if d < 30:
        return f"{d}d ago"
    mo = int(d / 30)
    return f"{mo}mo ago" if mo < 12 else f"{int(mo / 12)}y ago"


def _git(path: Path, *args: str, timeout: int = 10) -> str | None:
    """Run a git command, return stdout or None on failure."""
    try:
        r = subprocess.run(
            ["git", *args],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def dir_size(path: Path) -> int:
    """Get directory size in bytes. Uses platform-native tools when available."""
    system = platform.system()
    if system == "Linux":
        try:
            r = subprocess.run(
                ["du", "-sb", str(path)],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0:
                return int(r.stdout.split()[0])
        except Exception:
            pass
    elif system == "Darwin":
        try:
            r = subprocess.run(
                ["du", "-sk", str(path)],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0:
                return int(r.stdout.split()[0]) * 1024
        except Exception:
            pass
    # Fallback: pure-Python walk (Windows, or if du fails)
    total = 0
    try:
        for f in path.rglob("*"):
            if f.is_file():
                try:
                    total += f.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


# ── Detection ──────────────────────────────────────────


def detect_tech(path: Path) -> list[str]:
    try:
        names = {f.name for f in path.iterdir()}
    except OSError:
        return ["unknown"]
    techs: list[str] = []
    if "package.json" in names:
        techs.append("node")
    has_py = any(n.endswith(".py") for n in names)
    if has_py or names & {"requirements.txt", "pyproject.toml", "setup.py", "Pipfile"}:
        techs.append("python")
    if any(n.endswith((".csproj", ".sln", ".fsproj")) for n in names):
        techs.append("dotnet")
    if names & {"Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
        techs.append("docker")
    if "Cargo.toml" in names:
        techs.append("rust")
    if "go.mod" in names:
        techs.append("go")
    if any(n.endswith((".java", ".gradle", ".gradle.kts")) for n in names) or "pom.xml" in names:
        techs.append("java")
    if ".obsidian" in names:
        techs.append("obsidian")
    if not techs and any(n.endswith(".html") for n in names):
        techs.append("html")
    return techs or ["unknown"]


def get_git_info(path: Path) -> GitInfo | None:
    # Support both regular repos and worktrees
    git_marker = path / ".git"
    if not git_marker.exists():
        return None
    info = GitInfo()
    info.branch = _git(path, "rev-parse", "--abbrev-ref", "HEAD") or "?"
    porcelain = _git(path, "status", "--porcelain")
    info.dirty = bool(porcelain) if porcelain is not None else None
    info.remote = _git(path, "remote", "get-url", "origin")
    ab = _git(path, "rev-list", "--left-right", "--count", f"{info.branch}...@{{u}}")
    if ab:
        parts = ab.split()
        if len(parts) == 2:
            info.ahead, info.behind = int(parts[0]), int(parts[1])
    return info


def get_graphify(path: Path) -> GraphInfo | None:
    gdir = path / "graphify-out"
    if not gdir.is_dir():
        return None
    info = GraphInfo()
    for name in ("graph.json", "knowledge_graph.json"):
        gf = gdir / name
        if gf.exists():
            try:
                data = json.loads(gf.read_text(encoding="utf-8"))
                info.nodes = len(data.get("nodes", [])) if isinstance(data, dict) else 0
            except Exception:
                pass
            break
    return info


def last_modified(path: Path) -> datetime | None:
    try:
        ts = max(
            (f.stat().st_mtime for f in path.iterdir() if f.is_file()),
            default=path.stat().st_mtime,
        )
        return datetime.fromtimestamp(ts)
    except Exception:
        return None


# ── Scanning ───────────────────────────────────────────


def _skip_from_env() -> set[str]:
    """Read TBOARD_SKIP env var as comma-separated dir names."""
    raw = os.environ.get("TBOARD_SKIP", "")
    return {s.strip() for s in raw.split(",") if s.strip()}


def scan(workspace: Path, skip: set[str] | None = None) -> list[Project]:
    skip = skip if skip is not None else _skip_from_env()
    projects: list[Project] = []
    if not workspace.is_dir():
        return projects
    for item in sorted(workspace.iterdir()):
        if not item.is_dir() or item.name.startswith(".") or item.name in skip:
            continue
        projects.append(
            Project(
                name=item.name,
                path=item,
                tech=detect_tech(item),
                git=get_git_info(item),
                graphify=get_graphify(item),
                size=dir_size(item),
                has_node_modules=(item / "node_modules").is_dir(),
                modified=last_modified(item),
            )
        )
    return projects


# ── Actions ────────────────────────────────────────────


def create_project(
    workspace: Path, name: str, template: str = "empty",
) -> tuple[bool, str]:
    target = workspace / name
    if target.exists():
        return False, f"'{name}' already exists"
    target.mkdir(parents=True)
    if template == "node":
        (target / "package.json").write_text(
            json.dumps({"name": name, "version": "1.0.0", "main": "index.js"}, indent=2) + "\n",
            encoding="utf-8",
        )
        (target / "index.js").write_text(f"// {name}\n", encoding="utf-8")
    elif template == "python":
        (target / "main.py").write_text(
            f'"""{name}"""\n\n\ndef main():\n    pass\n\n\nif __name__ == "__main__":\n    main()\n',
            encoding="utf-8",
        )
        (target / "requirements.txt").touch()
    elif template == "dotnet":
        r = subprocess.run(
            ["dotnet", "new", "console", "-n", name, "-o", str(target)],
            capture_output=True, text=True,
        )
        if r.returncode != 0:
            return False, f"dotnet failed: {r.stderr.strip()}"
    return True, f"Created '{name}' ({template})"


def clone_repo(
    workspace: Path, url: str, name: str | None = None,
) -> tuple[bool, str]:
    target_name = name or url.rstrip("/").rsplit("/", 1)[-1].replace(".git", "")
    target = workspace / target_name
    if target.exists():
        return False, f"'{target_name}' already exists"
    r = subprocess.run(
        ["git", "clone", url, str(target)],
        capture_output=True, text=True, timeout=120,
    )
    if r.returncode == 0:
        return True, f"Cloned '{target_name}'"
    return False, f"Clone failed: {r.stderr.strip()}"


def clean_cache(
    path: Path, targets: list[str] | None = None,
) -> tuple[int, list[str]]:
    """Remove cache directories. Returns (freed_bytes, list of cleaned descriptions)."""
    targets = targets or CLEANABLE
    freed = 0
    cleaned: list[str] = []
    for t in targets:
        d = path / t
        if d.is_dir():
            sz = dir_size(d)
            shutil.rmtree(d, ignore_errors=True)
            freed += sz
            cleaned.append(f"{t} ({fmt_bytes(sz)})")
    return freed, cleaned


def git_fetch(path: Path) -> bool:
    return _git(path, "fetch", "--all", timeout=30) is not None
