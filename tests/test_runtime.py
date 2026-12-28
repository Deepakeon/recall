import sys
from concurrent.futures import ThreadPoolExecutor

from pathlib import Path
import pytest

@pytest.fixture(autouse=True)
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

from recall import refresh
from recall_runtime import configure, dispatch, record, root


def test_capture_persists_counts_and_deduplicates_events(monkeypatch, tmp_path):
    monkeypatch.setenv('HOME', str(tmp_path))
    (tmp_path / '.bash_history').write_text('echo baseline\n')
    refresh(tmp_path)
    (root() / 'managed').touch()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda i: record(str(i), 'echo repeated'), range(10)))
    record('0', 'echo repeated')
    (tmp_path / '.bash_history').write_text('echo repeated\n')
    assert dict((command, count) for command, count, _ in refresh(tmp_path)) == {
        'echo baseline': 1, 'echo repeated': 10,
    }
    assert refresh(tmp_path) == refresh(tmp_path)


def test_privacy_pause_and_clear(monkeypatch, tmp_path):
    monkeypatch.setenv('HOME', str(tmp_path))
    root().mkdir()
    (root() / 'managed').touch()
    record('1', 'PASSWORD=canary')
    record('2', ' private command')
    (root() / 'paused').touch()
    record('3', 'echo paused')
    (root() / 'paused').unlink()
    record('4', 'printf "a\\nb"')
    assert len(refresh(tmp_path)) == 1
    monkeypatch.setattr(sys, 'argv', ['recall', '--clear-history'])
    dispatch()
    assert refresh(tmp_path) == []


def test_configure_is_idempotent_and_preserves_user_settings(monkeypatch, tmp_path):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('ZDOTDIR', raising=False)
    root().mkdir()
    rc = tmp_path / '.bashrc'
    rc.write_text('export CUSTOM=yes\n')
    configure()
    configure()
    assert rc.read_text().count('# Recall managed') == 1
    configure(remove=True)
    assert rc.read_text().strip() == 'export CUSTOM=yes'


def test_real_shell_hooks(monkeypatch, tmp_path):
    import os
    import shutil
    import subprocess
    import pytest
    from recall_runtime import hook
    if os.name == 'nt':
        pytest.skip('Unix shell integration test')
    for shell in ('bash', 'zsh'):
        if not shutil.which(shell):
            continue
        home = tmp_path / shell
        binary = home / '.recall/bin/recall'
        binary.parent.mkdir(parents=True)
        binary.write_text('#!/bin/sh\ncat >> "$HOME/captured"\nprintf "\\n" >> "$HOME/captured"\n')
        binary.chmod(0o755)
        settings = 'HISTCONTROL=ignorespace\n' if shell == 'bash' else 'setopt HIST_IGNORE_SPACE\n'
        (home / ('.bashrc' if shell == 'bash' else '.zshrc')).write_text(settings + hook(shell))
        env = dict(os.environ, HOME=str(home), ZDOTDIR=str(home))
        subprocess.run([shell, '-i'], input='echo hello\n echo hidden\necho hello\nexit\n',
                       text=True, env=env, capture_output=True, timeout=20, check=True)
        commands = [c for c in (home / 'captured').read_text().splitlines() if c]
        assert commands == ['echo hello', 'echo hello']
