"""Run against a frozen executable on each release platform."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

binary = str(Path(sys.argv[1]).resolve())
with tempfile.TemporaryDirectory() as temporary:
    home = Path(temporary)
    env = dict(os.environ, HOME=temporary, USERPROFILE=temporary, ZDOTDIR=temporary)
    def run(*args, input=None):
        return subprocess.run([binary, *args], input=input, text=True, env=env,
                              cwd=temporary, capture_output=True, check=True).stdout
    assert '0.2.0' in run('--version')
    run('--install')
    run('--install')
    assert (home / '.bashrc').read_text().count('# Recall managed') == 1
    run('--record', 'session-1', input='echo frozen')
    run('--record', 'session-1', input='echo frozen')
    run('--record', 'session-2', input='echo frozen')
    assert '2\techo frozen' in run('--stats')
    run('--pause')
    run('--record', 'session-3', input='echo paused')
    assert 'paused' not in run('--stats')
    run('--resume')
    run('--clear-history')
    assert 'echo frozen' not in run('--stats')
    # Test uninstall with a different source executable, avoiding Windows file locks.
    run('--uninstall')
    assert '# Recall managed' not in (home / '.bashrc').read_text()
