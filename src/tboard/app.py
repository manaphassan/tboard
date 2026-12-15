"""Tboard — Terminal Project Monitor (Textual TUI)."""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Select,
    Static,
)

from tboard.scan import (
    CLEANABLE,
    TECH_LABEL,
    TECH_STYLE,
    Project,
    clean_cache,
    clone_repo,
    create_project,
    fmt_bytes,
    git_fetch,
    scan,
    time_ago,
)

# ── ASCII Logo & Animation ────────────────────────────

LOGO_LINES = [
    "▀█▀ █▄▄ █▀█ ▄▀█ █▀█ █▀▄",
    " █  █▄█ █▄█ █▀█ █▀▄ █▄▀",
]
LOGO_FLAT = "\n".join(LOGO_LINES)
TAGLINE = "Terminal Project Monitor  v0.1"
SPINNER = "⣾⣽⣻⢿⡿⣟⣯⣷"
GLITCH = "░▒▓█▄▀│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╳╲╱⌐¬¦±≡≈"
REFRESH_INTERVAL = 60  # auto-refresh seconds

# ── Tech display with emoji ───────────────────────────

TECH_ICON: dict[str, str] = {
    "node": "⬢", "python": "🐍", "dotnet": "◆", "docker": "🐳",
    "rust": "🦀", "go": "◈", "java": "☕", "obsidian": "💎",
    "html": "◇", "unknown": "·",
}


# ── Splash Screen ─────────────────────────────────────


class SplashScreen(Screen):
    """Animated glitch-decrypt splash shown while projects scan."""

    DEFAULT_CSS = """
    SplashScreen {
        align: center middle;
        background: $surface;
    }
    #splash-box {
        width: auto;
        height: auto;
        min-width: 42;
        padding: 2 4;
        border: heavy $accent;
        background: $panel;
    }
    #splash-logo {
        color: $accent;
        text-style: bold;
        text-align: center;
        min-height: 2;
    }
    #splash-tag {
        color: $text-muted;
        text-align: center;
        margin-top: 1;
    }
    #splash-status {
        color: $text;
        text-align: center;
        margin-top: 1;
    }
    """

    _frame: int = 0
    _phase: str = "glitch"  # glitch → waiting → done
    _scan_done: bool = False
    GLITCH_FRAMES: int = 35  # frames to fully resolve

    def compose(self) -> ComposeResult:
        with Vertical(id="splash-box"):
            yield Static("", id="splash-logo")
            yield Static("", id="splash-tag")
            yield Static("", id="splash-status")

    def on_mount(self) -> None:
        self._timer = self.set_interval(0.04, self._tick)
        self.set_timer(8.0, self._force_dismiss)

    def _tick(self) -> None:
        self._frame += 1

        if self._phase == "glitch":
            # Characters start random, progressively resolve to the real logo
            progress = min(self._frame / self.GLITCH_FRAMES, 1.0)
            lines: list[str] = []
            for line in LOGO_LINES:
                out: list[str] = []
                for ch in line:
                    if ch == " ":
                        out.append(" ")
                    elif random.random() < progress:
                        out.append(ch)
                    else:
                        out.append(random.choice(GLITCH))
                lines.append("".join(out))
            self.query_one("#splash-logo").update("\n".join(lines))

            if self._frame >= self.GLITCH_FRAMES:
                self.query_one("#splash-logo").update(LOGO_FLAT)
                self.query_one("#splash-tag").update(TAGLINE)
                self._phase = "waiting"
                self._frame = 0

        elif self._phase == "waiting":
            ch = SPINNER[self._frame % len(SPINNER)]
            self.query_one("#splash-status").update(f" {ch}  Scanning projects... ")
            if self._scan_done:
                self._phase = "done"
                self._timer.stop()
                self.set_timer(0.3, self._dismiss)

    def scan_complete(self) -> None:
        self._scan_done = True
        if self._phase == "glitch":
            self.query_one("#splash-logo").update(LOGO_FLAT)
            self.query_one("#splash-tag").update(TAGLINE)
            self._phase = "waiting"

    def _dismiss(self) -> None:
        try:
            self.app.pop_screen()
        except Exception:
            pass

    def _force_dismiss(self) -> None:
        if self._phase != "done":
            self._timer.stop()
            self._dismiss()

    def on_key(self) -> None:
        self._timer.stop()
        self._dismiss()


# ── Modal Dialogs ─────────────────────────────────────


class CreateModal(ModalScreen[tuple[str, str] | None]):
    DEFAULT_CSS = """
    CreateModal { align: center middle; }
    #create-box {
        width: 55;
        height: auto;
        padding: 1 2;
        border: thick $accent;
        background: $panel;
    }
    #create-box Label { margin: 1 0 0 0; }
    .modal-buttons { margin-top: 1; height: 3; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="create-box"):
            yield Label("[bold]⚡ Create New Project[/bold]")
            yield Label("Name:")
            yield Input(placeholder="my-project", id="name-input")
            yield Label("Template:")
            yield Select[str](
                [("Empty", "empty"), ("Node.js", "node"), ("Python", "python"), (".NET", "dotnet")],
                value="empty",
                id="tpl-select",
            )
            with Horizontal(classes="modal-buttons"):
                yield Button("Create", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok":
            name = self.query_one("#name-input", Input).value.strip()
            tpl = self.query_one("#tpl-select", Select).value
            if name:
                self.dismiss((name, str(tpl) if tpl != Select.BLANK else "empty"))
            else:
                self.notify("Name is required", severity="error")
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class CloneModal(ModalScreen[tuple[str, str | None] | None]):
    DEFAULT_CSS = """
    CloneModal { align: center middle; }
    #clone-box {
        width: 65;
        height: auto;
        padding: 1 2;
        border: thick $accent;
        background: $panel;
    }
    #clone-box Label { margin: 1 0 0 0; }
    .modal-buttons { margin-top: 1; height: 3; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="clone-box"):
            yield Label("[bold]📦 Clone Repository[/bold]")
            yield Label("Git URL:")
            yield Input(placeholder="https://github.com/user/repo.git", id="url-input")
            yield Label("Custom name (optional):")
            yield Input(placeholder="leave empty to use repo name", id="name-input")
            with Horizontal(classes="modal-buttons"):
                yield Button("Clone", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok":
            url = self.query_one("#url-input", Input).value.strip()
            name = self.query_one("#name-input", Input).value.strip() or None
            if url:
                self.dismiss((url, name))
            else:
                self.notify("URL is required", severity="error")
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class CleanModal(ModalScreen[list[str] | None]):
    DEFAULT_CSS = """
    CleanModal { align: center middle; }
    #clean-box {
        width: 48;
        height: auto;
        padding: 1 2;
        border: thick $accent;
        background: $panel;
    }
    .clean-item { height: 1; }
    .modal-buttons { margin-top: 1; height: 3; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, project_name: str, available: list[str]) -> None:
        super().__init__()
        self.project_name = project_name
        self.available = available

    def compose(self) -> ComposeResult:
        with Vertical(id="clean-box"):
            yield Label(f"[bold]🧹 Clean: {self.project_name}[/bold]")
            yield Static("")
            for item in self.available:
                yield Label(f"  • {item}", classes="clean-item")
            with Horizontal(classes="modal-buttons"):
                yield Button("Clean All", variant="warning", id="ok")
                yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok":
            self.dismiss(list(self.available))
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmModal(ModalScreen[bool]):
    DEFAULT_CSS = """
    ConfirmModal { align: center middle; }
    #confirm-box {
        width: 50;
        height: auto;
        padding: 1 2;
        border: thick $warning;
        background: $panel;
    }
    .modal-buttons { margin-top: 1; height: 3; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, message: str) -> None:
        super().__init__()
        self._message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-box"):
            yield Label(self._message)
            with Horizontal(classes="modal-buttons"):
                yield Button("Yes", variant="warning", id="yes")
                yield Button("No", variant="default", id="no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_cancel(self) -> None:
        self.dismiss(False)


# ── Main App ──────────────────────────────────────────


class TboardApp(App):
    TITLE = "Tboard"
    SUB_TITLE = "Terminal Project Monitor"

    DEFAULT_CSS = """
    Screen {
        background: $surface;
    }
    #stats-bar {
        dock: top;
        height: 3;
        background: $primary-background;
        padding: 0 2;
        content-align: center middle;
    }
    #search-bar {
        dock: top;
        height: 3;
        padding: 0 1;
        background: $panel;
    }
    #search-bar Horizontal {
        height: 3;
    }
    #search-input {
        width: 1fr;
        margin-right: 1;
    }
    #sort-label {
        width: auto;
        min-width: 22;
        padding: 1 2;
        content-align: center middle;
        color: $text-muted;
    }
    DataTable {
        height: 1fr;
    }
    """

    BINDINGS = [
        Binding("r", "refresh", "Refresh"),
        Binding("slash", "search", "Search"),
        Binding("s", "cycle_sort", "Sort"),
        Binding("n", "new_project", "New"),
        Binding("c", "clone_repo", "Clone"),
        Binding("d", "clean_cache", "Clean"),
        Binding("D", "clean_all", "Clean ALL", show=False),
        Binding("f", "fetch_git", "Fetch Git"),
        Binding("q", "quit", "Quit"),
    ]

    SORT_KEYS = ("name", "size", "modified", "nodes")

    def __init__(self, workspace: Path, skip_dirs: set[str] | None = None) -> None:
        super().__init__()
        self.workspace = workspace
        self.skip_dirs = skip_dirs
        self.projects: list[Project] = []
        self.search_query: str = ""
        self.sort_index: int = 0
        self.sort_asc: bool = True
        self._splash: SplashScreen | None = None
        self._countdown: int = REFRESH_INTERVAL
        self._last_width: int = 0

    # ── Compose ────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("", id="stats-bar")
        with Horizontal(id="search-bar"):
            yield Input(placeholder="Search projects...  (press / to focus)", id="search-input")
            yield Static("Sort: name ↑", id="sort-label")
        yield DataTable(id="project-table", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self._rebuild_columns()
        self._last_width = self.size.width

        # Show splash, start scanning in background
        self._splash = SplashScreen()
        self.push_screen(self._splash)
        self._do_scan()

        # Auto-refresh countdown (ticks every second)
        self.set_interval(1, self._tick_countdown)

    # ── Responsive columns ─────────────────────────────

    def _rebuild_columns(self) -> None:
        """Add columns based on current terminal width."""
        table = self.query_one(DataTable)
        table.clear(columns=True)
        w = self.size.width

        table.add_column("#", width=4, key="idx")
        table.add_column("Project", width=16, key="name")
        table.add_column("Tech", width=10, key="tech")
        table.add_column("Branch", width=14, key="branch")
        table.add_column("Status", width=9, key="status")
        if w > 85:
            table.add_column("↑↓", width=8, key="ab")
        if w > 105:
            table.add_column("Graph", width=10, key="graph")
        # Size gets a wider column for the bar
        table.add_column("Size", width=20 if w > 100 else 12, key="size")
        if w > 95:
            table.add_column("Modified", width=10, key="modified")

    def on_resize(self) -> None:
        w = self.size.width
        # Only rebuild if width changed significantly (avoids flicker)
        if abs(w - self._last_width) > 10:
            self._last_width = w
            self._rebuild_columns()
            self._update_table()

    # ── Auto-refresh countdown ─────────────────────────

    def _tick_countdown(self) -> None:
        self._countdown -= 1
        if self._countdown <= 0:
            self._countdown = REFRESH_INTERVAL
            self._do_scan()
        # Update subtitle with countdown
        self.sub_title = f"Next refresh in {self._countdown}s"

    # ── Scanning ───────────────────────────────────────

    @work(thread=True)
    def _do_scan(self) -> None:
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._on_scan_done)

    def _on_scan_done(self) -> None:
        self._countdown = REFRESH_INTERVAL
        self._update_stats()
        self._update_table()
        if self._splash:
            self._splash.scan_complete()
            self._splash = None
        self.set_timer(0.5, self._focus_table)

    def _focus_table(self) -> None:
        try:
            self.query_one(DataTable).focus()
        except Exception:
            pass

    # ── Data helpers ───────────────────────────────────

    def _get_filtered(self) -> list[Project]:
        projects = self.projects
        if self.search_query:
            q = self.search_query.lower()
            projects = [
                p
                for p in projects
                if q in p.name.lower()
                or any(q in t for t in p.tech)
                or (p.git is not None and q in p.git.branch.lower())
            ]

        key = self.SORT_KEYS[self.sort_index]

        def sort_fn(p: Project) -> object:
            if key == "name":
                return p.name.lower()
            if key == "size":
                return -(p.size or 0)
            if key == "modified":
                return -(p.modified.timestamp() if p.modified else 0)
            if key == "nodes":
                return -(p.graphify.nodes if p.graphify else 0)
            return p.name.lower()

        return sorted(projects, key=sort_fn, reverse=not self.sort_asc)

    @staticmethod
    def _size_bar(value: int, max_val: int, width: int = 8) -> Text:
        """Render a mini bar + size label."""
        if max_val <= 0:
            return Text(fmt_bytes(value))
        ratio = min(value / max_val, 1.0) if max_val else 0
        filled = round(ratio * width)
        bar = Text()
        bar.append("█" * filled, style="cyan")
        bar.append("░" * (width - filled), style="dim")
        bar.append(f" {fmt_bytes(value)}")
        return bar

    def _update_stats(self) -> None:
        total = len(self.projects)
        git_cnt = sum(1 for p in self.projects if p.git)
        graph_cnt = sum(1 for p in self.projects if p.graphify)
        nodes = sum(p.graphify.nodes for p in self.projects if p.graphify)
        disk = sum(p.size for p in self.projects)
        dirty_cnt = sum(1 for p in self.projects if p.git and p.git.dirty)
        nodes_str = f"{nodes / 1000:.1f}k" if nodes > 999 else str(nodes)
        self.query_one("#stats-bar", Static).update(
            f"⚡ [bold]Tboard[/bold]  │  "
            f"Projects [cyan]{total}[/cyan]  │  "
            f"Git [green]{git_cnt}[/green]  │  "
            f"Dirty [bold red]{dirty_cnt}[/bold red]  │  "
            f"Graphified [magenta]{graph_cnt}[/magenta]  │  "
            f"Nodes [yellow]{nodes_str}[/yellow]  │  "
            f"Disk [blue]{fmt_bytes(disk)}[/blue]"
        )

    def _update_table(self) -> None:
        table = self.query_one(DataTable)
        w = self.size.width
        show_ab = w > 85
        show_graph = w > 105
        show_modified = w > 95
        wide_size = w > 100

        table.clear()
        filtered = self._get_filtered()
        max_size = max((p.size for p in filtered), default=1) or 1

        for i, p in enumerate(filtered, 1):
            # Tech — emoji + colored label
            techs = Text()
            for tech in p.tech:
                icon = TECH_ICON.get(tech, "·")
                label = TECH_LABEL.get(tech, tech)
                techs.append(f"{icon}{label}", style=TECH_STYLE.get(tech, "dim"))
                techs.append(" ")

            # Git status — colored dots
            branch: Text | str = Text("—", style="dim")
            status: Text | str = Text("○", style="dim")
            ab: Text | str = Text("—", style="dim")
            if p.git:
                branch = Text(p.git.branch[:14])
                if p.git.dirty is True:
                    status = Text("● dirty", style="bold red")
                elif p.git.dirty is False:
                    status = Text("● clean", style="green")
                else:
                    status = Text("○ ???", style="dim")
                parts: list[str] = []
                if p.git.ahead:
                    parts.append(f"↑{p.git.ahead}")
                if p.git.behind:
                    parts.append(f"↓{p.git.behind}")
                ab = Text(" ".join(parts)) if parts else Text("—", style="dim")

            # Graph
            graph: Text | str = Text("—", style="dim")
            if p.graphify:
                n = p.graphify.nodes
                graph = Text(f"✓ {n}" if n else "✓", style="magenta")

            # Size — bar + label
            if wide_size:
                size_text = self._size_bar(p.size, max_size)
            else:
                size_text = Text(fmt_bytes(p.size))
            if p.has_node_modules:
                size_text.append(" ⚠", style="yellow")

            # Modified
            mod = time_ago(p.modified)

            # Build row based on visible columns
            row: list[str | Text] = [str(i), p.name, techs, branch, status]
            if show_ab:
                row.append(ab)
            if show_graph:
                row.append(graph)
            row.append(size_text)
            if show_modified:
                row.append(mod)

            table.add_row(*row, key=p.name)

        # Sort indicator
        key = self.SORT_KEYS[self.sort_index]
        arrow = "↑" if self.sort_asc else "↓"
        self.query_one("#sort-label", Static).update(f"Sort: {key} {arrow}")

    # ── Key Actions ────────────────────────────────────

    def action_refresh(self) -> None:
        self._countdown = REFRESH_INTERVAL
        self.notify("Scanning...")
        self._do_scan()

    def action_search(self) -> None:
        self.query_one("#search-input", Input).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self.search_query = event.value.strip()
            self._update_table()

    def action_cycle_sort(self) -> None:
        self.sort_index = (self.sort_index + 1) % len(self.SORT_KEYS)
        self.sort_asc = True
        self._update_table()
        key = self.SORT_KEYS[self.sort_index]
        self.notify(f"Sort: {key}")

    # ── Create ─────────────────────────────────────────

    def action_new_project(self) -> None:
        def on_result(result: tuple[str, str] | None) -> None:
            if result:
                name, tpl = result
                self._do_create(name, tpl)

        self.push_screen(CreateModal(), callback=on_result)

    @work(thread=True)
    def _do_create(self, name: str, template: str) -> None:
        ok, msg = create_project(self.workspace, name, template)
        self.call_from_thread(self.notify, msg, severity="information" if ok else "error")
        if ok:
            self.projects = scan(self.workspace, skip=self.skip_dirs)
            self.call_from_thread(self._update_stats)
            self.call_from_thread(self._update_table)

    # ── Clone ──────────────────────────────────────────

    def action_clone_repo(self) -> None:
        def on_result(result: tuple[str, str | None] | None) -> None:
            if result:
                url, name = result
                self._do_clone(url, name)

        self.push_screen(CloneModal(), callback=on_result)

    @work(thread=True)
    def _do_clone(self, url: str, name: str | None) -> None:
        self.call_from_thread(self.notify, "Cloning repository...")
        ok, msg = clone_repo(self.workspace, url, name)
        self.call_from_thread(self.notify, msg, severity="information" if ok else "error")
        if ok:
            self.projects = scan(self.workspace, skip=self.skip_dirs)
            self.call_from_thread(self._update_stats)
            self.call_from_thread(self._update_table)

    # ── Clean ──────────────────────────────────────────

    def action_clean_cache(self) -> None:
        table = self.query_one(DataTable)
        row_idx = table.cursor_row
        filtered = self._get_filtered()
        if not filtered or row_idx < 0 or row_idx >= len(filtered):
            self.notify("Select a project first (use ↑↓)", severity="warning")
            return
        project = filtered[row_idx]
        available = [t for t in CLEANABLE if (project.path / t).is_dir()]
        if not available:
            self.notify(f"Nothing to clean in {project.name}")
            return

        def on_result(targets: list[str] | None) -> None:
            if targets:
                self._do_clean(project, targets)

        self.push_screen(CleanModal(project.name, available), callback=on_result)

    @work(thread=True)
    def _do_clean(self, project: Project, targets: list[str]) -> None:
        freed, cleaned = clean_cache(project.path, targets)
        self.call_from_thread(
            self.notify,
            f"Freed {fmt_bytes(freed)} from {project.name}",
            severity="information",
        )
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._update_stats)
        self.call_from_thread(self._update_table)

    def action_clean_all(self) -> None:
        def on_confirm(yes: bool) -> None:
            if yes:
                self._do_clean_all()

        self.push_screen(
            ConfirmModal("[bold]Clean ALL caches[/bold] across every project?\nThis removes node_modules, __pycache__, dist, build, etc."),
            callback=on_confirm,
        )

    @work(thread=True)
    def _do_clean_all(self) -> None:
        self.call_from_thread(self.notify, "Cleaning all caches...")
        total_freed = 0
        for p in self.projects:
            freed, _ = clean_cache(p.path)
            total_freed += freed
        self.call_from_thread(
            self.notify,
            f"All caches cleaned — freed {fmt_bytes(total_freed)}",
            severity="information",
        )
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._update_stats)
        self.call_from_thread(self._update_table)

    # ── Fetch Git ──────────────────────────────────────

    def action_fetch_git(self) -> None:
        self._do_fetch()

    @work(thread=True)
    def _do_fetch(self) -> None:
        self.call_from_thread(self.notify, "Fetching all git repos...")
        count = sum(1 for p in self.projects if p.git and git_fetch(p.path))
        self.call_from_thread(
            self.notify,
            f"Fetched {count} repos",
            severity="information",
        )
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._update_stats)
        self.call_from_thread(self._update_table)


# ── Entry Point ───────────────────────────────────────


def main() -> None:
    import argparse

    from tboard import __version__

    parser = argparse.ArgumentParser(
        prog="tboard",
        description="\u26a1 Tboard \u2014 Terminal Project Monitor",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=os.environ.get("TBOARD_ROOT", "."),
        help="workspace directory to monitor (default: cwd or TBOARD_ROOT env)",
    )
    parser.add_argument(
        "--skip",
        default=None,
        help="comma-separated dir names to skip (default: TBOARD_SKIP env)",
    )
    parser.add_argument(
        "--version", "-V",
        action="version",
        version=f"tboard {__version__}",
    )
    args = parser.parse_args()

    workspace = Path(args.path).resolve()
    if not workspace.is_dir():
        print(f"Error: '{workspace}' is not a directory")
        sys.exit(1)

    skip: set[str] | None = None
    if args.skip is not None:
        skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    # If --skip not given, scan() reads TBOARD_SKIP env internally

    TboardApp(workspace=workspace, skip_dirs=skip).run()
