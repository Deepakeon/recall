"""Standalone installation and shell history capture."""
import os
import shutil
import sqlite3
import sys
import subprocess
from pathlib import Path

MARK = '# Recall managed shell integration'


def root():
    return Path.home() / '.recall'


def connection():
    root().mkdir(mode=0o700, exist_ok=True)
    db = sqlite3.connect(root() / 'history.db', timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS history(command TEXT PRIMARY KEY, uses INTEGER)')
    db.execute('CREATE TABLE IF NOT EXISTS bookmarks(command TEXT PRIMARY KEY)')
    db.execute('CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY)')
    return db


def record(event, command):
    from recall import SENSITIVE
    if (root() / 'paused').exists() or not command.strip() or command.startswith(' ') or SENSITIVE.search(command):
        return
    with connection() as db:
        if db.execute('INSERT OR IGNORE INTO events VALUES (?)', (event,)).rowcount:
            db.execute('INSERT OR REPLACE INTO history VALUES (?, coalesce((SELECT uses FROM history WHERE command=?), 0)+1)', (command, command))


def hook(shell):
    # The source guard also prevents duplicate callbacks in a running shell.
    prefix = '''case $- in *i*) ;; *) return ;; esac
[ -n "${_RECALL_LOADED:-}" ] && return
_RECALL_LOADED=1
export PATH="$HOME/.recall/bin:$PATH"
_RECALL_SESSION="$$-$(date +%s)"
'''
    prefix += '_RECALL_LAST=$HISTCMD\n'
    if shell == 'bash':
        return prefix + '''_recall_capture() {
    local number="$HISTCMD" command
    [ "${_RECALL_LAST:-}" = "$number" ] && return
    _RECALL_LAST=$number
    command=$(HISTTIMEFORMAT= builtin fc -ln -1 2>/dev/null) || return
    command="${command#\t }"
    printf '%s' "$command" | recall --record "$_RECALL_SESSION-$number" >/dev/null 2>&1
}
if [[ $(declare -p PROMPT_COMMAND 2>/dev/null) == 'declare -a'* ]]; then
    PROMPT_COMMAND+=(_recall_capture)
else
    PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND; }_recall_capture"
fi
'''
    return prefix + '''autoload -Uz add-zsh-hook
_recall_capture() {
    local number=$HISTCMD command
    command=$(fc -ln -1 2>/dev/null) || return
    [[ $command == \" \"* || -z $command ]] && return
    [[ ${_RECALL_LAST:-} == $number ]] && return
    _RECALL_LAST=$number
    printf '%s' "$command" | recall --record "$_RECALL_SESSION-$number" >/dev/null 2>&1
}
add-zsh-hook precmd _recall_capture
'''


def configure(remove=False):
    for shell, filename in (('bash', '.bashrc'), ('bash', '.bash_profile'), ('zsh', '.zshrc')):
        rc = Path.home() / filename
        if shell == 'zsh' and os.environ.get('ZDOTDIR'):
            rc = Path(os.environ['ZDOTDIR']) / '.zshrc'
        line = f'{MARK}\n[ ! -f "$HOME/.recall/{shell}.sh" ] || . "$HOME/.recall/{shell}.sh"\n'
        if filename == '.bash_profile' and not rc.exists():
            alternatives = [Path.home() / '.bash_login', Path.home() / '.profile']
            rc = next((path for path in alternatives if path.exists()), rc)
        text = rc.read_text() if rc.exists() else ''
        text = text.replace(line, '')
        if not remove:
            text = text.rstrip('\n') + '\n' + line
            (root() / f'{shell}.sh').write_text(hook(shell))
        rc.parent.mkdir(parents=True, exist_ok=True)
        rc.write_text(text)


def dispatch():
    args = sys.argv[1:]
    if not args or args[0] not in {'--install', '--uninstall', '--record', '--pause', '--resume', '--clear-history', '--version'}:
        return False
    action = args[0]
    if action == '--version':
        print('Recall 0.2.0')
    elif action == '--record':
        if len(args) != 2:
            raise SystemExit('--record requires an event identifier')
        record(args[1], sys.stdin.read())
    elif action == '--install':
        from recall import refresh
        refresh(Path.home())
        root().mkdir(mode=0o700, exist_ok=True)
        binary = Path(sys.executable) if getattr(sys, 'frozen', False) else None
        if binary is None:
            raise SystemExit('Use the standalone executable to install.')
        target = root() / 'bin' / ('recall.exe' if os.name == 'nt' else 'recall')
        target.parent.mkdir(exist_ok=True)
        if binary.resolve() != target.resolve():
            shutil.copy2(binary, target)
        (root() / 'managed').touch()
        configure()
        print('Installed. Restart Bash or Zsh to enable Recall. Existing data retained.')
    elif action == '--uninstall':
        configure(remove=True)
        for shell in ('bash', 'zsh'):
            (root() / f'{shell}.sh').unlink(missing_ok=True)
        target = root() if '--purge' in args else root() / 'bin'
        if os.name == 'nt' and target in Path(sys.executable).parents:
            env = dict(os.environ, RECALL_REMOVE=str(target))
            subprocess.Popen(['powershell.exe', '-NoProfile', '-Command',
                              f'Wait-Process -Id {os.getpid()} -ErrorAction SilentlyContinue; '
                              'Remove-Item -LiteralPath $env:RECALL_REMOVE -Recurse -Force'],
                             env=env, cwd=os.environ.get('SystemRoot', 'C:\\Windows'),
                             creationflags=subprocess.CREATE_NO_WINDOW)
        elif target.exists():
            shutil.rmtree(target)
        print('Uninstalled. Restart your shells. Data retained unless --purge was supplied.')
    elif action == '--pause':
        root().mkdir(mode=0o700, exist_ok=True)
        (root() / 'paused').touch()
    elif action == '--resume':
        (root() / 'paused').unlink(missing_ok=True)
    elif action == '--clear-history':
        with connection() as db:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('DELETE FROM history')
            db.execute('DELETE FROM events')
            db.execute('DELETE FROM bookmarks')
            db.execute('PRAGMA secure_delete=ON')
        print('History and bookmarks cleared.')
    return True
