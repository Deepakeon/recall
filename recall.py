import re
import sqlite3
from contextlib import closing
from pathlib import Path
from collections.abc import Iterator
import typer
from rich.text import Text
from textual.app import App, ComposeResult
from textual.widgets import DataTable, Footer, Header, Static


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


def refresh(home: Path) -> list[tuple[str, int, bool]]:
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


class Browser(App[None]):
    TITLE = "Recall"
    BINDINGS = [("escape", "quit", "Exit")]
    CSS = "DataTable { height: 1fr; }"

    def __init__(self, home: Path):
        super().__init__()
        self.home = home

    def compose(self) -> ComposeResult:
        yield Header()
        yield DataTable(cursor_type="row")
        yield Footer()


    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns("Saved", "Uses", "Command")
        for command, count, saved in refresh(self.home):
            display = "".join(c if c.isprintable() else repr(c)[1:-1] for c in command)
            table.add_row("★" if saved else "☆", str(count), Text(display))
        if not table.row_count:
            self.mount(Static("No commands found in Bash or Zsh history.", id="empty"), before=table)
        table.focus()


def browse() -> None:
    Browser(Path.home()).run()


def main() -> None:
    typer.run(browse)
