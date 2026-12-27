from recall import refresh


def test_refresh_merges_shells_without_inflating_counts(tmp_path):
    (tmp_path / ".bash_history").write_text("#1700000000\nls\npwd\n")
    zsh = tmp_path / ".zsh_history"
    zsh.write_text(": 1800000000:0;git status\n: 1800000001:0;ls\n")
    expected = [("ls", 2, False), ("git status", 1, False), ("pwd", 1, False)]
    assert refresh(tmp_path) == expected
    assert refresh(tmp_path) == expected
    zsh.write_text(zsh.read_text() + ": 1800000002:0;pwd\n")
    assert refresh(tmp_path)[0] == ("pwd", 2, False)


def test_secrets_never_reach_storage_or_results(tmp_path):
    (tmp_path / ".bash_history").write_text("export API_TOKEN=canary1\nls\nPASSWORD='canary2'\n")
    (tmp_path / ".zsh_history").write_text(
        ": 1700000000:0;curl --password canary3\n"
        "env \\\nGITHUB_TOKEN=canary4 run\nls\n"
    )
    assert refresh(tmp_path) == [("ls", 2, False)]
    data = (tmp_path / ".recall/history.db").read_bytes()
    assert b"canary" not in data
    assert b"SQLite format" in data


def test_escaped_backslash_preserves_next_bash_command(tmp_path):
    command = r"echo \\"
    (tmp_path / ".bash_history").write_text(command + "\npwd\n")
    assert refresh(tmp_path) == [("pwd", 1, False), (command, 1, False)]
