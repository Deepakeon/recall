import asyncio

import pytest
import recall

from textual.widgets import DataTable, Input, TextArea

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
            assert list(map(str, table.get_row_at(1))) == ["☆", "2", command]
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
                return [str(table.get_row_at(i)[2]) for i in range(table.row_count)]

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
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setattr(Browser, "run", lambda self: "printf tested > ran.txt; exit 7")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 7
    assert (tmp_path / "ran.txt").read_text() == "tested"
