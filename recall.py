import re
import sqlite3
from contextlib import closing
from pathlib import Path
from collections.abc import Iterator

import typer
from rapidfuzz import fuzz, process
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Header, Input, Static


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


def refresh(home: Path) -> list[HistoryRow]:
    records = [item for shell in ("bash", "zsh")
               for item in entries(home / f".{shell}_history")]
    counts: dict[str, int] = {}
    for _, command in sorted(records, key=lambda item: item[0]):
        # Reinsert repeats last so SQLite rowids follow most recent use.
        counts[command] = counts.pop(command, 0) + 1

    directory = home / ".recall"
    directory.mkdir(mode=0o700, exist_ok=True)
    with closing(sqlite3.connect(directory / "history.db")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS history(command TEXT PRIMARY KEY, uses INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS bookmarks(command TEXT PRIMARY KEY)")
        db.execute("DELETE FROM history")
        db.executemany("INSERT INTO history VALUES (?, ?)", counts.items())
        return db.execute("""
            SELECT h.command, h.uses, b.command IS NOT NULL
            FROM history h LEFT JOIN bookmarks b USING(command)
            ORDER BY h.rowid DESC
        """).fetchall()


class HistorySearch:
    def __init__(self, recent_rows: list[HistoryRow]):
        self.rows = recent_rows
        self.commands = [command.casefold() for command, _, _ in recent_rows]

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


class Browser(App[None]):
    TITLE = "Recall"
    BINDINGS = [
        ("escape", "quit", "Exit"),
        Binding("up", "previous_result", show=False, priority=True),
        Binding("down", "next_result", show=False, priority=True),
    ]
    CSS = "DataTable { height: 1fr; }"

    def __init__(self, home: Path, query: str = ""):
        super().__init__()
        self.home = home
        self.initial_query = query
        self.search = HistorySearch([])

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(self.initial_query, placeholder="Search commands")
        yield Static("", id="empty")
        yield DataTable(cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.search = HistorySearch(refresh(self.home))
        self.query_one(DataTable).add_columns("Saved", "Uses", "Command")
        self.show_results(self.initial_query)
        self.query_one(Input).focus()

    def show_results(self, query: str) -> None:
        table = self.query_one(DataTable)
        table.clear()
        for command, count, saved in self.search.find(query):
            display = "".join(c if c.isprintable() else repr(c)[1:-1] for c in command)
            table.add_row("★" if saved else "☆", str(count), Text(display))

        message = self.query_one("#empty", Static)
        message.display = not table.row_count
        if self.search.rows:
            message.update("No matches. Clear the search field to see recent commands.")
        else:
            message.update("No commands found in Bash or Zsh history.")

    def on_input_changed(self, event: Input.Changed) -> None:
        self.show_results(event.value)

    def on_input_submitted(self) -> None:
        self.query_one(DataTable).focus()

    def action_previous_result(self) -> None:
        table = self.query_one(DataTable)
        if table.row_count:
            table.action_cursor_up()

    def action_next_result(self) -> None:
        table = self.query_one(DataTable)
        if table.row_count:
            table.action_cursor_down()


def browse(query: str = typer.Argument("", help="Initial search query.")) -> None:
    Browser(Path.home(), query).run()


def main() -> None:
    typer.run(browse)
