import os
import re
import shlex
import sqlite3
import subprocess
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from shutil import which

import typer
from textual import on
from rapidfuzz import fuzz, process
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import DataTable, Footer, Header, Input, Select, Static, TextArea


SENSITIVE = re.compile(
    r"""(?:token|pass(?:word|wd)?|secret|api[_-]?key|access[_-]?key)["']?\s*[:=]"""
    r"|--[\w-]*(?:token|password|secret|api-key)\s+|authorization\s*:|bearer\s+",
    re.IGNORECASE,
)


def entries(path: Path) -> Iterator[tuple[float, str]]:
    try:
        timestamp = path.stat().st_mtime
        lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    except FileNotFoundError:
        return

    pending = ""
    for line in lines:
        if not pending:
            if path.name == ".bash_history" and re.fullmatch(r"#\d{9,12}", line):
                timestamp = int(line[1:])
                continue
            if path.name == ".zsh_history" and (match := re.match(r": (\d{1,12}):\d+;", line)):
                timestamp = int(match[1])
                line = line[match.end():]
        if (len(line) - len(line.rstrip("\\"))) % 2:
            pending += line[:-1] + "\n"
            continue
        command = pending + line
        pending = ""
        if command.strip() and not SENSITIVE.search(command):
            yield timestamp, command


HistoryRow = tuple[str, int, bool]
HISTORY_DB = Path(".recall/history.db")


def refresh(home: Path, *, saved_only: bool = False) -> list[HistoryRow]:
    records = [item for shell in ("bash", "zsh")
               for item in entries(home / f".{shell}_history")
               if not (home / ".recall/managed").exists()]
    counts: dict[str, int] = {}
    for _, command in sorted(records, key=lambda item: item[0]):
        # Reinsert repeats last so SQLite rowids follow most recent use.
        counts[command] = counts.pop(command, 0) + 1

    database = home / HISTORY_DB
    database.parent.mkdir(mode=0o700, exist_ok=True)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS history(command TEXT PRIMARY KEY, uses INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS bookmarks(command TEXT PRIMARY KEY)")
        if not (home / ".recall/managed").exists():
            db.execute("DELETE FROM history")
            db.executemany("INSERT INTO history VALUES (?, ?)", counts.items())
        if saved_only:
            return db.execute("""
                SELECT b.command, coalesce(h.uses, 0), 1
                FROM bookmarks b LEFT JOIN history h USING(command)
                ORDER BY h.rowid DESC, b.rowid DESC
            """).fetchall()
        return db.execute("""
            SELECT h.command, h.uses, b.command IS NOT NULL
            FROM history h LEFT JOIN bookmarks b USING(command)
            ORDER BY h.rowid DESC
        """).fetchall()


def set_bookmark(home: Path, command: str, saved: bool) -> None:
    with closing(sqlite3.connect(home / HISTORY_DB)) as db, db:
        if saved:
            db.execute("INSERT OR IGNORE INTO bookmarks VALUES (?)", (command,))
        else:
            db.execute("DELETE FROM bookmarks WHERE command = ?", (command,))


TOOL_CATEGORIES = {
    "git": "Git",
    "docker": "Containers",
    "podman": "Containers",
    "docker-compose": "Containers",
    "npm": "JavaScript",
    "npx": "JavaScript",
    "pnpm": "JavaScript",
    "yarn": "JavaScript",
    "node": "JavaScript",
    "bun": "JavaScript",
    "pip": "Python",
    "pip3": "Python",
    "uv": "Python",
    "pytest": "Python",
}
CATEGORIES = sorted({*TOOL_CATEGORIES.values(), "Other"})
ALL_CATEGORIES = "All categories"


def categorize(command: str) -> str:
    lexer = shlex.shlex(command.lstrip(), posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return "Other"

    for token in tokens:
        if re.match(r"[A-Za-z_][A-Za-z_0-9]*=", token):
            continue
        executable = token.rsplit("/", 1)[-1]
        if executable in {"sudo", "env"}:
            continue
        if re.fullmatch(r"python(?:[23](?:\.\d+)?)?", executable):
            return "Python"
        return TOOL_CATEGORIES.get(executable, "Other")
    return "Other"


class HistorySearch:
    def __init__(self, recent_rows: list[HistoryRow]):
        self.rows = recent_rows
        self.commands = [command.casefold() for command, _, _ in recent_rows]
        self.categories = {command: categorize(command) for command, _, _ in recent_rows}

    def find(self, query: str) -> list[HistoryRow]:
        query = query.strip().casefold()
        if not query:
            return self.rows

        matches = process.extract(
            query, self.commands, scorer=fuzz.WRatio, score_cutoff=65, limit=None
        )

        def rank(match: tuple[str, float, int]) -> tuple[int, float, int, int]:
            command, score, index = match
            if command == query:
                tier = 3
            elif command.startswith(query):
                tier = 2
            else:
                tier = int(query in command)
            return tier, score if tier == 0 else 0, self.rows[index][1], -index

        return [self.rows[index] for _, _, index in sorted(matches, key=rank, reverse=True)]


def copy_command(command: str) -> bool:
    for helper, *args in (
        ("clip.exe",),
        ("pbcopy",),
        ("wl-copy",),
        ("xclip", "-selection", "clipboard"),
        ("xsel", "--clipboard", "--input"),
    ):
        executable = which(helper)
        if executable is None:
            continue
        try:
            result = subprocess.run(
                [executable, *args],
                input=command.encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return True
    return False


class ManualCopy(ModalScreen[None]):
    BINDINGS = [("escape", "dismiss", "Back")]
    CSS = """
    ManualCopy { align: center middle; }
    ManualCopy TextArea { height: 60%; width: 90%; }
    ManualCopy Static { width: 90%; }
    """

    def __init__(self, command: str):
        super().__init__()
        self.command = command

    def compose(self) -> ComposeResult:
        yield Static("Clipboard unavailable. Select the command and copy it using your terminal.")
        yield TextArea(self.command, read_only=True)
        yield Footer()


class ConfirmRun(ModalScreen[bool]):
    BINDINGS = [("enter", "confirm", "Run"), ("escape", "dismiss", "Cancel")]
    CSS = """
    ConfirmRun { align: center middle; }
    ConfirmRun TextArea { height: 60%; width: 90%; }
    ConfirmRun Static { width: 90%; }
    """

    def __init__(self, command: str):
        super().__init__()
        self.command = command

    def compose(self) -> ComposeResult:
        yield Static("Run this command in the current directory? Enter to run, Esc to cancel.")
        yield TextArea(self.command, read_only=True)
        yield Footer()

    def action_confirm(self) -> None:
        self.dismiss(True)


def display_command(command: str) -> str:
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in command)


class Browser(App[str | None]):
    TITLE = "Recall"
    BINDINGS = [
        ("escape", "quit", "Exit"),
        Binding("ctrl+c", "copy_result", "Copy", priority=True),
        Binding("ctrl+b", "toggle_bookmark", "Bookmark", priority=True),
        Binding("ctrl+r", "run_result", "Run…", priority=True),
        Binding("up", "previous_result", show=False, priority=True),
        Binding("down", "next_result", show=False, priority=True),
    ]
    CSS = "DataTable { height: 1fr; }"

    def __init__(self, home: Path, query: str = "", *, saved_only: bool = False):
        super().__init__()
        self.home = home
        self.initial_query = query
        self.saved_only = saved_only
        if saved_only:
            self.sub_title = "Bookmarks"
        self.search = HistorySearch([])
        self.results: list[HistoryRow] = []

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(self.initial_query, placeholder="Search commands")
        yield Select(
            [(category, category) for category in (ALL_CATEGORIES, *CATEGORIES)],
            allow_blank=False, value=ALL_CATEGORIES, id="category",
        )
        yield Static("", id="empty")
        yield DataTable(cursor_type="row")
        yield Static("", id="clipboard-status")
        yield Footer()

    def on_mount(self) -> None:
        self.search = HistorySearch(refresh(self.home, saved_only=self.saved_only))
        self.query_one(DataTable).add_columns("Saved", "Uses", "Category", "Command")
        self.show_results(self.initial_query)
        self.query_one(Input).focus()

    def show_results(self, query: str, cursor_row: int = 0) -> None:
        table = self.query_one(DataTable)
        table.clear()
        category = self.query_one("#category", Select).value
        self.results = [
            row for row in self.search.find(query)
            if category == ALL_CATEGORIES or self.search.categories[row[0]] == category
        ]
        for command, count, saved in self.results:
            table.add_row(
                "★" if saved else "☆", str(count), self.search.categories[command], Text(display_command(command))
            )

        if table.row_count:
            table.move_cursor(row=min(cursor_row, table.row_count - 1))

        message = self.query_one("#empty", Static)
        message.display = not table.row_count
        if self.search.rows and category != ALL_CATEGORIES:
            message.update("No matches in this category. Choose All categories to widen the search.")
        elif self.search.rows:
            source = "bookmarked" if self.saved_only else "recent"
            message.update(f"No matches. Clear the search field to see {source} commands.")
        elif self.saved_only:
            message.update("No bookmarked commands. Open recall and press Ctrl+B to save a command.")
        else:
            message.update("No commands found in Bash or Zsh history.")

    def on_input_changed(self, event: Input.Changed) -> None:
        self.query_one("#clipboard-status", Static).update("")
        self.show_results(event.value)

    @on(Select.Changed, "#category")
    def on_category_changed(self) -> None:
        self.show_results(self.query_one(Input).value)

    def on_data_table_row_highlighted(self) -> None:
        self.query_one("#clipboard-status", Static).update("")

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        browsing_actions = {"copy_result", "run_result", "toggle_bookmark", "previous_result", "next_result"}
        if action in browsing_actions:
            if isinstance(self.screen, (ManualCopy, ConfirmRun)):
                return False
            category = self.query_one("#category", Select)
            if category.has_focus or category.expanded:
                return False
        return super().check_action(action, parameters)

    def action_toggle_bookmark(self) -> None:
        if not self.results:
            return

        cursor_row = self.query_one(DataTable).cursor_row
        command, _, saved = self.results[cursor_row]
        try:
            set_bookmark(self.home, command, not saved)
        except sqlite3.Error:
            self.notify("Could not update the bookmark.", severity="error")
            return

        if self.saved_only:
            rows = [row for row in self.search.rows if row[0] != command]
        else:
            rows = [(text, count, not saved if text == command else bookmarked)
                    for text, count, bookmarked in self.search.rows]
        self.search = HistorySearch(rows)
        self.show_results(self.query_one(Input).value, cursor_row)

    def action_copy_result(self) -> None:
        table = self.query_one(DataTable)
        if self.results:
            command, _, _ = self.results[table.cursor_row]
            status = self.query_one("#clipboard-status", Static)
            if copy_command(command):
                status.update("Command copied.")
            else:
                status.update("")
                self.push_screen(ManualCopy(command))

    def action_run_result(self) -> None:
        table = self.query_one(DataTable)
        if self.results:
            command, _, _ = self.results[table.cursor_row]

            def run_if_confirmed(confirmed: bool | None) -> None:
                if confirmed:
                    self.exit(command)

            self.push_screen(ConfirmRun(command), run_if_confirmed)

    def action_previous_result(self) -> None:
        table = self.query_one(DataTable)
        if table.row_count:
            table.action_cursor_up()

    def action_next_result(self) -> None:
        table = self.query_one(DataTable)
        if table.row_count:
            table.action_cursor_down()


def print_stats(rows: list[HistoryRow], query: str, *, saved_only: bool) -> None:
    if not rows:
        typer.echo("No bookmarked commands." if saved_only else "No commands found in Bash or Zsh history.")
        return

    if query.strip():
        matching_commands = {command for command, _, _ in HistorySearch(rows).find(query)}
        rows = [row for row in rows if row[0] in matching_commands]
        if not rows:
            typer.echo("No matching commands.")
            return

    for command, count, _ in sorted(rows, key=lambda row: row[1], reverse=True):
        typer.echo(f"{count}\t{display_command(command)}")


def browse(
    query: str = typer.Argument("", help="Initial search query."),
    saved: bool = typer.Option(False, "--saved", help="Browse bookmarked commands."),
    stats: bool = typer.Option(False, "--stats", help="Print usage counts by command."),
) -> None:
    home = Path.home()
    if stats:
        print_stats(refresh(home, saved_only=saved), query, saved_only=saved)
        return

    command = Browser(home, query, saved_only=saved).run()
    if command is None:
        return

    shell = os.environ.get("SHELL") or (which("bash") if os.name == "nt" else "/bin/sh")
    if not shell:
        typer.echo("Bash is required to run commands on Windows.", err=True)
        raise typer.Exit(1)
    try:
        result = subprocess.run([shell, "-c", command], check=False)
    except OSError as error:
        typer.echo(f"Could not start {shell}: {error.strerror}", err=True)
        raise typer.Exit(1) from error
    except KeyboardInterrupt:
        raise typer.Exit(130) from None
    raise typer.Exit(result.returncode if result.returncode >= 0 else 128 - result.returncode)


def main() -> None:
    from recall_runtime import dispatch
    if not dispatch():
        typer.run(browse)
