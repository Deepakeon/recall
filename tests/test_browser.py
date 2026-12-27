import asyncio

from textual.widgets import DataTable, Input

from recall import Browser


def test_keyboard_navigation_never_runs_commands(tmp_path):
    marker = tmp_path / "unexpected"
    command = f"touch {marker}"
    (tmp_path / ".bash_history").write_text(f"ls\n{command}\n{command}\n")

    async def browse():
        app = Browser(tmp_path)
        async with app.run_test() as pilot:
            table = app.query_one(DataTable)
            assert list(map(str, table.get_row_at(0))) == ["☆", "2", command]
            field = app.query_one(Input)
            assert field.has_focus
            await pilot.press("down")
            assert table.cursor_row == 1
            await pilot.press("up")
            assert field.has_focus
            await pilot.press("enter")
            assert table.cursor_row == 0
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
