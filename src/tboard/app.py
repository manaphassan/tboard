"""Tboard — Terminal Project Monitor (Textual TUI)."""

from __future__ import annotations

import os
import random
import shutil
import subprocess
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
    Footer,
    Header,
    Input,
    Label,
    OptionList,
    Select,
    Static,
)
from textual.widgets.option_list import Option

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

# ── Constants ─────────────────────────────────────────

LOGO_LINES = [
    "▀█▀ █▄▄ █▀█ ▄▀█ █▀█ █▀▄",
    " █  █▄█ █▄█ █▀█ █▀▄ █▄▀",
]
LOGO_FLAT = "\n".join(LOGO_LINES)
TAGLINE = "Terminal Project Monitor  v0.1"
SPINNER = "⣾⣽⣻⢿⡿⣟⣯⣷"
GLITCH = "░▒▓█▄▀│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╳╲╱⌐¬¦±≡≈"
REFRESH_INTERVAL = 60

TECH_ICON: dict[str, str] = {
    "node": "⬢", "python": "🐍", "dotnet": "◆", "docker": "🐳",
    "rust": "🦀", "go": "◈", "java": "☕", "obsidian": "💎",
    "html": "◇", "unknown": "○",
}


# ── MetricBox Widget ──────────────────────────────────


class MetricBox(Static):
    """Single stat card with animated counter."""

    DEFAULT_CSS = """
    MetricBox {
        width: 1fr;
        height: 100%;
        text-align: center;
        border: round $primary-lighten-2;
        margin: 0 1;
        padding: 1 1 0 1;
    }
    MetricBox.--flash {
        border: round $accent;
    }
    """

    def __init__(self, label: str, color: str = "cyan", **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._label = label
        self._color = color
        self._target: int = 0
        self._current: int = 0
        self._is_bytes: bool = False

    def on_mount(self) -> None:
        self._render_value()

    def set_value(self, value: int, is_bytes: bool = False) -> None:
        self._target = value
        self._current = 0
        self._is_bytes = is_bytes

    def animate_tick(self) -> bool:
        if self._current >= self._target:
            return True
        step = max(1, (self._target - self._current) // 4)
        self._current = min(self._current + step, self._target)
        self._render_value()
        return self._current >= self._target

    def set_immediate(self, value: int, is_bytes: bool = False) -> None:
        self._target = value
        self._current = value
        self._is_bytes = is_bytes
        self._render_value()

    def _render_value(self) -> None:
        v = self._current
        if self._is_bytes:
            s = fmt_bytes(v)
        elif v > 999_999:
            s = f"{v / 1_000_000:.1f}M"
        elif v > 999:
            s = f"{v / 1000:.1f}k"
        else:
            s = str(v) if v else "\u2014"
        self.update(Text.from_markup(
            f"[bold {self._color}]{s}[/]\n[dim]{self._label}[/]",
            justify="center",
        ))


# ── Splash Screen ─────────────────────────────────────


class SplashScreen(Screen):
    """Glitch-decrypt splash shown while projects scan."""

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
    _phase: str = "glitch"
    _scan_done: bool = False
    GLITCH_FRAMES: int = 35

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
            progress = min(self._frame / self.GLITCH_FRAMES, 1.0)
            lines: list[str] = []
            for line in LOGO_LINES:
                out = [ch if ch == " " or random.random() < progress else random.choice(GLITCH) for ch in line]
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
            try:
                self.query_one("#splash-logo").update(LOGO_FLAT)
                self.query_one("#splash-tag").update(TAGLINE)
            except Exception:
                pass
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
    #create-box { width: 55; height: auto; padding: 1 2; border: thick $accent; background: $panel; }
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
                value="empty", id="tpl-select",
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
    #clone-box { width: 65; height: auto; padding: 1 2; border: thick $accent; background: $panel; }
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
    #clean-box { width: 48; height: auto; padding: 1 2; border: thick $accent; background: $panel; }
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
        self.dismiss(list(self.available) if event.button.id == "ok" else None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmModal(ModalScreen[bool]):
    DEFAULT_CSS = """
    ConfirmModal { align: center middle; }
    #confirm-box { width: 50; height: auto; padding: 1 2; border: thick $warning; background: $panel; }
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
    Screen { background: $surface; }

    #metrics-bar {
        height: 7;
        padding: 1 1;
    }

    #search-bar {
        height: 3;
        padding: 0 1;
        background: $panel;
    }
    #search-bar Horizontal { height: 3; }
    #search-input { width: 1fr; margin-right: 1; }
    #sort-label {
        width: auto;
        min-width: 26;
        padding: 1 2;
        content-align: center middle;
        color: $text-muted;
    }

    #col-header {
        height: 1;
        padding: 0 1;
        background: $primary-background;
        color: $text-muted;
    }
    #project-list {
        height: 1fr;
        width: 100%;
    }
    """

    BINDINGS = [
        Binding("r", "refresh", "Refresh"),
        Binding("slash", "search", "Search"),
        Binding("s", "cycle_sort", "Sort"),
        Binding("e", "open_editor", "Editor"),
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
        self._filtered: list[Project] = []
        self.search_query: str = ""
        self.sort_index: int = 0
        self.sort_asc: bool = True
        self._splash: SplashScreen | None = None
        self._countdown: int = REFRESH_INTERVAL
        self._metric_timer: object | None = None

    # ── Layout ─────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="metrics-bar"):
            yield MetricBox("Projects", "cyan", id="m-projects")
            yield MetricBox("Git Repos", "green", id="m-git")
            yield MetricBox("Dirty", "red", id="m-dirty")
            yield MetricBox("Graph Nodes", "yellow", id="m-nodes")
            yield MetricBox("Disk", "blue", id="m-disk")
        with Horizontal(id="search-bar"):
            yield Input(placeholder="Search projects...  (press / to focus)", id="search-input")
            yield Static("Sort: name \u2191", id="sort-label")
        yield Static("", id="col-header")
        yield OptionList(id="project-list")
        yield Footer()

    def on_mount(self) -> None:
        self._splash = SplashScreen()
        self.push_screen(self._splash)
        self._do_scan()
        self.set_interval(1, self._tick_countdown)

    # ── Scanning ───────────────────────────────────────

    @work(thread=True)
    def _do_scan(self) -> None:
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._on_scan_done)

    def _on_scan_done(self) -> None:
        self._countdown = REFRESH_INTERVAL
        self._start_metric_animation()
        self._rebuild_cards()
        if self._splash:
            try:
                self._splash.scan_complete()
            except Exception:
                pass
            self._splash = None
        self.set_timer(0.6, self._focus_list)

    def _focus_list(self) -> None:
        try:
            self.query_one("#project-list", OptionList).focus()
        except Exception:
            pass

    # ── Metric animation ───────────────────────────────

    def _start_metric_animation(self) -> None:
        total = len(self.projects)
        git_cnt = sum(1 for p in self.projects if p.git)
        dirty = sum(1 for p in self.projects if p.git and p.git.dirty)
        nodes = sum(p.graphify.nodes for p in self.projects if p.graphify)
        disk = sum(p.size for p in self.projects)

        self.query_one("#m-projects", MetricBox).set_value(total)
        self.query_one("#m-git", MetricBox).set_value(git_cnt)
        self.query_one("#m-dirty", MetricBox).set_value(dirty)
        self.query_one("#m-nodes", MetricBox).set_value(nodes)
        self.query_one("#m-disk", MetricBox).set_value(disk, is_bytes=True)

        # Flash borders
        for box in self.query(MetricBox):
            box.add_class("--flash")
        self.set_timer(0.6, self._remove_flash)

        # Start counter animation
        if self._metric_timer:
            try:
                self._metric_timer.stop()  # type: ignore[union-attr]
            except Exception:
                pass
        self._metric_timer = self.set_interval(0.05, self._animate_metrics)

    def _animate_metrics(self) -> None:
        all_done = all(box.animate_tick() for box in self.query(MetricBox))
        if all_done and self._metric_timer:
            try:
                self._metric_timer.stop()  # type: ignore[union-attr]
            except Exception:
                pass
            self._metric_timer = None

    def _remove_flash(self) -> None:
        for box in self.query(MetricBox):
            box.remove_class("--flash")

    # ── Auto-refresh ───────────────────────────────────

    def _tick_countdown(self) -> None:
        self._countdown -= 1
        if self._countdown <= 0:
            self._countdown = REFRESH_INTERVAL
            self._do_scan()
        self.sub_title = f"Next refresh in {self._countdown}s"

    # ── Card rendering ─────────────────────────────────

    def _get_filtered(self) -> list[Project]:
        projects = self.projects
        if self.search_query:
            q = self.search_query.lower()
            projects = [
                p for p in projects
                if q in p.name.lower()
                or any(q in t for t in p.tech)
                or (p.git is not None and q in p.git.branch.lower())
            ]
        key = self.SORT_KEYS[self.sort_index]

        def sort_fn(p: Project) -> object:
            if key == "name":    return p.name.lower()
            if key == "size":    return -(p.size or 0)
            if key == "modified": return -(p.modified.timestamp() if p.modified else 0)
            if key == "nodes":   return -(p.graphify.nodes if p.graphify else 0)
            return p.name.lower()

        return sorted(projects, key=sort_fn, reverse=not self.sort_asc)

    def _col_widths(self) -> dict[str, int]:
        """Compute column widths from actual data, with padding."""
        projects = self._filtered or self.projects
        w_name = max((len(p.name) for p in projects), default=8) + 2
        w_name = max(min(w_name, 24), 10)
        w_branch = max((len(p.git.branch) if p.git else 0 for p in projects), default=6) + 2
        w_branch = max(min(w_branch, 18), 8)
        return {"dot": 2, "name": w_name, "branch": w_branch, "sync": 10, "graph": 8, "age": 8, "tech": 3}

    def _build_header(self, cw: dict[str, int]) -> Text:
        t = Text()
        t.append("  ")
        t.append("Project".ljust(cw["name"]), style="bold")
        t.append("Branch".ljust(cw["branch"]), style="bold")
        t.append("Sync".ljust(cw["sync"]), style="bold")
        t.append("Graph".ljust(cw["graph"]), style="bold")
        t.append("Age".ljust(cw["age"]), style="bold")
        t.append("  T", style="bold")
        return t

    @staticmethod
    def _size_bar(value: int, max_val: int, width: int = 16) -> Text:
        """Log-scale size bar so outliers don't flatten the rest."""
        import math
        if max_val <= 0 or value <= 0:
            bar = Text()
            bar.append("░" * width, style="dim")
            bar.append(f" {fmt_bytes(value)}")
            return bar
        # Log scale: log(value)/log(max) gives much better distribution
        log_ratio = math.log(max(value, 1)) / math.log(max(max_val, 2))
        ratio = min(max(log_ratio, 0.0), 1.0)
        filled = round(ratio * width)
        bar = Text()
        # Gradient: low=dim cyan, mid=cyan, high=bold cyan
        if filled > 0:
            lo = min(filled, width // 3)
            mid = min(filled - lo, width // 3)
            hi = filled - lo - mid
            bar.append("█" * lo, style="dark_cyan")
            bar.append("█" * mid, style="cyan")
            bar.append("█" * hi, style="bold cyan")
        bar.append("░" * (width - filled), style="dim")
        bar.append(f" {fmt_bytes(value)}")
        return bar

    def _build_card(self, p: Project, max_size: int, cw: dict[str, int]) -> Text:
        """Build 2-line card with dynamic aligned columns."""
        t = Text()
        wn = cw["name"]
        wb = cw["branch"]
        ws = cw["sync"]
        wg = cw["graph"]
        wa = cw["age"]

        # Status dot
        if p.git and p.git.dirty is True:
            t.append("\u25cf ", style="bold red")
        elif p.git and p.git.dirty is False:
            t.append("\u25cf ", style="green")
        else:
            t.append("  ")

        # Name
        t.append(p.name[:wn].ljust(wn), style="bold")

        # Branch
        if p.git:
            t.append(p.git.branch[:wb].ljust(wb), style="cyan")
        else:
            t.append("".ljust(wb), style="dim")

        # Sync
        sync_parts: list[str] = []
        if p.git and p.git.ahead:
            sync_parts.append(f"\u2191{p.git.ahead}")
        if p.git and p.git.behind:
            sync_parts.append(f"\u2193{p.git.behind}")
        sync_str = " ".join(sync_parts)[:ws].ljust(ws)
        if p.git and p.git.behind:
            t.append(sync_str, style="bold red")
        elif p.git and p.git.ahead:
            t.append(sync_str, style="bold yellow")
        else:
            t.append(sync_str, style="dim")

        # Graph
        if p.graphify and p.graphify.nodes:
            n = p.graphify.nodes
            ns = f"\u2713{n / 1000:.1f}k" if n > 999 else f"\u2713{n}"
            t.append(ns[:wg].ljust(wg), style="magenta")
        else:
            t.append("".ljust(wg))

        # Age
        t.append(time_ago(p.modified)[:wa].ljust(wa), style="dim")

        # Tech icon
        icon = ""
        for tech in p.tech:
            if tech != "unknown":
                icon = TECH_ICON.get(tech, "")
                break
        t.append(f" {icon}" if icon else "  ", style=TECH_STYLE.get(p.tech[0], "dim"))

        t.append("\n")

        # Line 2: size bar
        t.append("  ")
        t.append_text(self._size_bar(p.size, max_size))
        if p.has_node_modules:
            t.append(" \u26a0", style="yellow")

        return t

    def _rebuild_cards(self) -> None:
        ol = self.query_one("#project-list", OptionList)
        old_idx = ol.highlighted

        ol.clear_options()
        self._filtered = self._get_filtered()
        max_size = max((p.size for p in self._filtered), default=1) or 1
        cw = self._col_widths()

        # Update column header
        try:
            self.query_one("#col-header", Static).update(self._build_header(cw))
        except Exception:
            pass

        for p in self._filtered:
            ol.add_option(Option(self._build_card(p, max_size, cw), id=p.name))

        # Restore selection
        if old_idx is not None and self._filtered:
            ol.highlighted = min(old_idx, len(self._filtered) - 1)

        # Sort label
        key = self.SORT_KEYS[self.sort_index]
        arrow = "↑" if self.sort_asc else "↓"
        count = len(self._filtered)
        total = len(self.projects)
        showing = f"  {count}/{total}" if count != total else f"  {total}"
        self.query_one("#sort-label", Static).update(f"Sort: {key} {arrow}{showing}")

    # ── Selected project helper ────────────────────────

    def _get_selected_project(self) -> Project | None:
        try:
            ol = self.query_one("#project-list", OptionList)
        except Exception:
            return None
        idx = ol.highlighted
        if idx is not None and 0 <= idx < len(self._filtered):
            return self._filtered[idx]
        return None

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
            self._rebuild_cards()

    def action_cycle_sort(self) -> None:
        self.sort_index = (self.sort_index + 1) % len(self.SORT_KEYS)
        self.sort_asc = True
        self._rebuild_cards()
        self.notify(f"Sort: {self.SORT_KEYS[self.sort_index]}")

    # ── Open in editor ─────────────────────────────────

    def action_open_editor(self) -> None:
        project = self._get_selected_project()
        if not project:
            self.notify("No project selected", severity="warning")
            return
        editor = os.environ.get("EDITOR") or os.environ.get("VISUAL")
        if not editor:
            for cmd in ("code", "zed", "cursor", "vim", "nvim", "nano"):
                if shutil.which(cmd):
                    editor = cmd
                    break
        if not editor:
            self.notify("Set $EDITOR env var", severity="error")
            return
        subprocess.Popen([editor, str(project.path)])
        self.notify(f"Opening {project.name} in {Path(editor).stem}")

    # ── Create ─────────────────────────────────────────

    def action_new_project(self) -> None:
        def on_result(result: tuple[str, str] | None) -> None:
            if result:
                self._do_create(*result)
        self.push_screen(CreateModal(), callback=on_result)

    @work(thread=True)
    def _do_create(self, name: str, template: str) -> None:
        ok, msg = create_project(self.workspace, name, template)
        self.call_from_thread(self.notify, msg, severity="information" if ok else "error")
        if ok:
            self.projects = scan(self.workspace, skip=self.skip_dirs)
            self.call_from_thread(self._start_metric_animation)
            self.call_from_thread(self._rebuild_cards)

    # ── Clone ──────────────────────────────────────────

    def action_clone_repo(self) -> None:
        def on_result(result: tuple[str, str | None] | None) -> None:
            if result:
                self._do_clone(*result)
        self.push_screen(CloneModal(), callback=on_result)

    @work(thread=True)
    def _do_clone(self, url: str, name: str | None) -> None:
        self.call_from_thread(self.notify, "Cloning...")
        ok, msg = clone_repo(self.workspace, url, name)
        self.call_from_thread(self.notify, msg, severity="information" if ok else "error")
        if ok:
            self.projects = scan(self.workspace, skip=self.skip_dirs)
            self.call_from_thread(self._start_metric_animation)
            self.call_from_thread(self._rebuild_cards)

    # ── Clean ──────────────────────────────────────────

    def action_clean_cache(self) -> None:
        project = self._get_selected_project()
        if not project:
            self.notify("Select a project first (↑↓)", severity="warning")
            return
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
        freed, _ = clean_cache(project.path, targets)
        self.call_from_thread(self.notify, f"Freed {fmt_bytes(freed)} from {project.name}", severity="information")
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._start_metric_animation)
        self.call_from_thread(self._rebuild_cards)

    def action_clean_all(self) -> None:
        def on_confirm(yes: bool) -> None:
            if yes:
                self._do_clean_all()
        self.push_screen(
            ConfirmModal("[bold]Clean ALL caches[/bold] across every project?\nRemoves node_modules, __pycache__, dist, build, etc."),
            callback=on_confirm,
        )

    @work(thread=True)
    def _do_clean_all(self) -> None:
        self.call_from_thread(self.notify, "Cleaning all caches...")
        total_freed = sum(clean_cache(p.path)[0] for p in self.projects)
        self.call_from_thread(self.notify, f"Freed {fmt_bytes(total_freed)}", severity="information")
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._start_metric_animation)
        self.call_from_thread(self._rebuild_cards)

    # ── Fetch Git ──────────────────────────────────────

    def action_fetch_git(self) -> None:
        self._do_fetch()

    @work(thread=True)
    def _do_fetch(self) -> None:
        self.call_from_thread(self.notify, "Fetching all git repos...")
        count = sum(1 for p in self.projects if p.git and git_fetch(p.path))
        self.call_from_thread(self.notify, f"Fetched {count} repos", severity="information")
        self.projects = scan(self.workspace, skip=self.skip_dirs)
        self.call_from_thread(self._start_metric_animation)
        self.call_from_thread(self._rebuild_cards)


# ── Entry Point ───────────────────────────────────────


def main() -> None:
    import argparse
    from tboard import __version__

    parser = argparse.ArgumentParser(
        prog="tboard",
        description="\u26a1 Tboard \u2014 Terminal Project Monitor",
    )
    parser.add_argument(
        "path", nargs="?",
        default=os.environ.get("TBOARD_ROOT", "."),
        help="workspace directory to monitor (default: cwd or TBOARD_ROOT env)",
    )
    parser.add_argument(
        "--skip", default=None,
        help="comma-separated dir names to skip (default: TBOARD_SKIP env)",
    )
    parser.add_argument(
        "--version", "-V", action="version",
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

    TboardApp(workspace=workspace, skip_dirs=skip).run()
