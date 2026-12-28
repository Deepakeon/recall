import asyncio

import pytest
from textual.widgets import DataTable, Input, Select, TextArea

import recall
from recall import Browser


@pytest.mark.parametrize("clipboard_available", [True, False])
def test_copy_selected_command_without_running_it(tmp_path, monkeypatch, clipboard_available):
    copied = []

    def fake_clipboard(command):
        copied.append(command)
        return clipboard_available

    monkeypatch.setattr(recall, "copy_command", fake_clipboard)
    marker = tmp_path / "unexpected"
    command = f"touch {marker}"
    (tmp_path / ".bash_history").write_text(f"{command}\n{command}\nls\n")

    async def browse():
        app = Browser(tmp_path)
        async with app.run_test() as pilot:
            table = app.query_one(DataTable)
            assert list(map(str, table.get_row_at(1))) == ["☆", "2", "Other", command]
            field = app.query_one(Input)
            assert field.has_focus
            await pilot.press("down")
            assert table.cursor_row == 1
            assert field.has_focus
            await pilot.press("enter")
            assert copied == []
            await pilot.press("ctrl+c")
            assert copied == [command]
            if clipboard_available:
                assert app.query_one("#clipboard-status").content == "Command copied."
                await pilot.press("up")
                assert app.query_one("#clipboard-status").content == ""
                await pilot.press("down")
            else:
                assert app.screen.query_one(TextArea).text == command
                await pilot.press("escape")
                assert app.is_running
            assert table.cursor_row == 1
            await pilot.press("escape")
            assert not app.is_running

    asyncio.run(browse())
    assert not marker.exists()


def test_empty_and_missing_history(tmp_path):
    async def browse():
        app = Browser(tmp_path)
        async with app.run_test() as pilot:
            assert "No commands" in str(app.query_one("#empty").content)
            await pilot.press("escape")

    asyncio.run(browse())
    (tmp_path / ".zsh_history").touch()
    asyncio.run(browse())


def test_search_at_launch_and_while_browsing(tmp_path):
    (tmp_path / ".bash_history").write_text(
        "docker ps\ndocker ps\ndocker ls\ndocker run\necho docker\ndocker\npwd\n"
    )

    async def browse():
        app = Browser(tmp_path, query="docker")
        async with app.run_test() as pilot:
            table = app.query_one(DataTable)
            field = app.query_one(Input)

            def commands():
                return [str(table.get_row_at(i)[3]) for i in range(table.row_count)]

            expected = ["docker", "docker ps", "docker run", "docker ls", "echo docker"]
            assert commands() == expected
            await pilot.press("home", "shift+end", *"dokcer")
            assert field.value == "dokcer"
            await pilot.pause()
            assert "docker" in commands()
            field.value = "docker"
            await pilot.pause()
            assert commands() == expected
            field.value = "zzzzzzzzz"
            await pilot.pause()
            assert not commands()
            assert "clear" in str(app.query_one("#empty").content).lower()
            await pilot.press("ctrl+l")
            assert field.value == "zzzzzzzzz"
            await pilot.press("home", "shift+end", "backspace")
            await pilot.pause()
            assert commands()[0] == "pwd"

    asyncio.run(browse())


def test_run_requires_confirmation_and_returns_exact_command(tmp_path):
    command = "printf '%s' 'selected command'"
    (tmp_path / ".bash_history").write_text(command + "\nls\n")

    async def browse():
        app = Browser(tmp_path)
        async with app.run_test() as pilot:
            await pilot.press("down", "ctrl+r")
            assert app.screen.query_one(TextArea).text == command
            await pilot.press("escape")
            assert app.is_running
            assert app.return_value is None
            await pilot.press("ctrl+r", "enter")
            assert not app.is_running
            assert app.return_value == command

    asyncio.run(browse())


def test_cli_runs_confirmed_command_and_preserves_exit_status(tmp_path, monkeypatch):
    import typer
    from typer.testing import CliRunner

    cli = typer.Typer()
    cli.command()(recall.browse)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SHELL", __import__("shutil").which("bash") or "/bin/sh")
    monkeypatch.setattr(Browser, "run", lambda self: "printf tested > ran.txt; exit 7")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 7
    assert (tmp_path / "ran.txt").read_text() == "tested"


def test_bookmarks_survive_reopening_and_can_be_removed_in_either_view(tmp_path):
    history = tmp_path / ".bash_history"
    history.write_text("git status\ngit status\npwd\n")

    async def browse():
        async with Browser(tmp_path).run_test() as pilot:
            app = pilot.app
            table = app.query_one(DataTable)
            await pilot.press("down", "ctrl+b")
            assert list(map(str, table.get_row_at(1))) == ["★", "2", "Git", "git status"]
            assert table.cursor_row == 1
            await pilot.press("up", "ctrl+b", "ctrl+b")
            assert list(map(str, table.get_row_at(0))) == ["☆", "1", "Other", "pwd"]

        async with Browser(tmp_path, saved_only=True).run_test() as pilot:
            table = pilot.app.query_one(DataTable)
            assert table.row_count == 1
            assert list(map(str, table.get_row_at(0))) == ["★", "2", "Git", "git status"]

        history.write_text("pwd\n")
        async with Browser(tmp_path, saved_only=True).run_test() as pilot:
            app = pilot.app
            table = app.query_one(DataTable)
            assert list(map(str, table.get_row_at(0))) == ["★", "0", "Git", "git status"]
            await pilot.press("ctrl+b")
            assert table.row_count == 0
            assert "No bookmarked commands" in str(app.query_one("#empty").content)

        history.write_text("git status\ngit status\n")
        async with Browser(tmp_path).run_test() as pilot:
            table = pilot.app.query_one(DataTable)
            assert list(map(str, table.get_row_at(0))) == ["☆", "2", "Git", "git status"]

    asyncio.run(browse())


def test_saved_cli_option_opens_bookmark_search(monkeypatch):
    import typer
    from typer.testing import CliRunner

    opened = []

    class FakeBrowser:
        def __init__(self, home, query, *, saved_only):
            opened.append((query, saved_only))

        def run(self):
            return None

    cli = typer.Typer()
    cli.command()(recall.browse)
    monkeypatch.setattr(recall, "Browser", FakeBrowser)

    result = CliRunner().invoke(cli, ["--saved", "git"])
    assert result.exit_code == 0
    assert opened == [("git", True)]


def test_categories_are_local_and_filter_search_results(tmp_path):
    marker = tmp_path / "unexpected"
    fixtures = {
        "git status": "Git",
        "/usr/bin/git log": "Git",
        "sudo docker ps": "Containers",
        "env NODE_ENV=test pnpm test": "JavaScript",
        "PYTHONPATH=src python3.11 -m pytest": "Python",
        "git status|python3 -m json.tool": "Git",
        "docker ps && git status": "Containers",
        "sudo -u git": "Other",
        "git 'unfinished": "Other",
        r"FOO=bar\ngit status": "Other",
        f"touch {marker}": "Other",
    }
    (tmp_path / ".bash_history").write_text(
        "\n".join(command.replace(r"\n", "\\\n") for command in fixtures) + "\n"
    )

    async def browse():
        app = Browser(tmp_path)
        async with app.run_test() as pilot:
            table = app.query_one(DataTable)
            field = app.query_one(Input)

            def displayed():
                return {str(row[3]): str(row[2])
                        for row in (table.get_row_at(i) for i in range(table.row_count))}

            assert displayed() == fixtures
            await pilot.press("tab")
            assert app.query_one(Select).has_focus
            await pilot.press("enter", "down", "enter")
            assert set(displayed().values()) == {"Containers"}

            await pilot.press("shift+tab", *"git")
            assert set(displayed()) == {"docker ps && git status"}
            await pilot.press("tab", "enter", "up", "enter")
            assert field.value == "git"
            assert "git status" in displayed()
            assert "docker ps && git status" in displayed()

    asyncio.run(browse())
    assert not marker.exists()
