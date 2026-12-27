import asyncio

from textual.widgets import DataTable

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
            await pilot.press("down")
            assert table.cursor_row == 1
            await pilot.press("up", "enter")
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
