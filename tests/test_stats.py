import typer
from typer.testing import CliRunner

import recall


def invoke_stats(monkeypatch, tmp_path, *arguments):
    monkeypatch.setattr(recall.Path, "home", lambda: tmp_path)
    app = typer.Typer()
    app.command()(recall.browse)
    result = CliRunner().invoke(app, ["--stats", *arguments])
    assert result.exit_code == 0, result.output
    return result.output


def test_stats_counts_filtered_history_without_inflating_repeated_launches(monkeypatch, tmp_path):
    bash = tmp_path / ".bash_history"
    zsh = tmp_path / ".zsh_history"
    bash.write_text("git status\ngit status\nls\nPASSWORD=synthetic-secret\n")
    zsh.write_text("ls\ngit status\n")

    expected = "3\tgit status\n2\tls\n"
    assert invoke_stats(monkeypatch, tmp_path) == expected
    assert invoke_stats(monkeypatch, tmp_path) == expected
    zsh.write_text("ls\ngit status\nls\n")
    assert invoke_stats(monkeypatch, tmp_path) == "3\tls\n3\tgit status\n"


def test_stats_handles_missing_and_filtered_history(monkeypatch, tmp_path):
    expected = "No commands found in Bash or Zsh history.\n"
    assert invoke_stats(monkeypatch, tmp_path) == expected
    (tmp_path / ".bash_history").write_text("API_TOKEN=synthetic-secret\n")
    assert invoke_stats(monkeypatch, tmp_path) == expected


def test_stats_can_filter_and_print_commands_without_control_characters(monkeypatch, tmp_path):
    (tmp_path / ".bash_history").write_text("git status\ngit status\nprintf '\x1b[31m'\n")
    assert invoke_stats(monkeypatch, tmp_path) == "2\tgit status\n1\tprintf '\\x1b[31m'\n"
    assert invoke_stats(monkeypatch, tmp_path, "git") == "2\tgit status\n"
    assert invoke_stats(monkeypatch, tmp_path, "zzzzzzzzz") == "No matching commands.\n"
    assert invoke_stats(monkeypatch, tmp_path, "--saved") == "No bookmarked commands.\n"
    recall.set_bookmark(tmp_path, "git status", True)
    assert invoke_stats(monkeypatch, tmp_path, "--saved") == "2\tgit status\n"
