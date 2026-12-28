# Recall

Recall is an offline terminal browser for Bash and Zsh history. Search past commands, bookmark them, and copy or run a selected entry.

## Local setup

Use Python 3.11 or newer on Linux or macOS.

```sh
git clone https://github.com/Deepakeon/recall.git
cd recall
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
recall
```

If you already have a virtual environment, activate it and start at the install command.

## Everyday use

| Command | What it does |
| --- | --- |
| `recall` | Browse recent commands. Type to search by fragment or with a typo. |
| `recall docker` | Open the browser with a search query. |
| `recall --saved` | Browse and search bookmarks, even after entries leave shell history. |
| `recall --stats` | Print commands by usage count, highest first. Add a query or `--saved` to narrow the report. |
| `recall --stats \| less` | Page through the report. Press Space for the next page or `q` to quit. |

| Key | What it does |
| --- | --- |
| ↑ / ↓ | Move through results while typing. |
| Tab | From search, reach the category picker. Press Enter to open it and choose **All categories** to clear the filter. |
| Ctrl+B | Add or remove a bookmark. |
| Ctrl+C | Copy the selected command. |
| Ctrl+R | Preview the selected command. Press Enter to run it in the current directory or Esc to cancel. |
| Esc | Close the current dialog or exit the browser. |

Categories are assigned locally by executable. Recall covers common Git, container, JavaScript, and Python tools. Other commands appear under **Other**.

On Ubuntu Wayland, install the clipboard helper with `sudo apt install wl-clipboard`. Recall also supports `xclip` or `xsel` on X11 and `pbcopy` on macOS. When no helper works, Recall displays the full command for manual copying.

## Local data

Recall reads commands already written to `~/.bash_history` and `~/.zsh_history` and stores a plaintext index and bookmarks in `~/.recall/history.db`. Secret filtering is best effort. Confirmed commands run in a new process using your configured shell, so session-only aliases and functions may be unavailable.

## Development

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
python3 -m mypy recall.py
```

## Standalone installation (0.2)

Release packages target x86-64 Linux with glibc 2.35 or newer (Ubuntu 22.04+),
WSL2 using that Linux package, and Windows 10/11 using Git Bash. Zsh is supported
on Linux and WSL. Native PowerShell, CMD, MSYS2 Zsh and ARM builds are outside
this release's support matrix.

Download the ZIP and its `.sha256` from GitHub Releases, verify with
`sha256sum -c recall-Linux-x86_64.zip.sha256` (or `Get-FileHash` on Windows),
and extract it. On Linux/WSL run `chmod +x recall` then `./recall --install`.
On Windows run `./recall.exe --install` from Git Bash. Restart your shell.
The installer copies the executable to `~/.recall/bin` and adds guarded source
lines to Bash startup files and `.zshrc` (respecting `ZDOTDIR`).
Existing Bash login profiles are preserved. All features are
available through `recall` from any directory, including IDE terminals.

Upgrade by downloading and verifying the next package, then running its
executable with `--install` again. Close running Recall browsers before upgrading.
History and bookmarks in `~/.recall/history.db` are retained. Existing history is
imported before automatic capture is enabled, and subsequent imports are disabled
to avoid counting captured commands twice. Keep `HISTFILE` enabled for capture.
Shell history exclusions and secret filtering can omit commands. Filtering is
best effort and the database is plaintext. No network or background service is
used. A fresh browser or `--stats` invocation reads commands captured by other
open sessions. An already open browser updates when reopened.

`recall --pause` pauses capture across sessions, `recall --resume` resumes it,
and `recall --clear-history` removes history and bookmarks permanently.
Commands captured while paused are not later imported. Shells installed later
can be configured by repeating `--install`. Existing shell hooks are preserved.

To uninstall, run `recall --uninstall` and restart your shells. Data is retained.
Use `recall --uninstall --purge` to also permanently delete all Recall data.
On Windows, executable removal completes after Recall exits. For missing commands check that the shell was restarted, that
history is enabled, and that capture is not paused. Linux clipboard helpers are
optional as described above. Git Bash uses `clip.exe`.

Maintainers can build locally with `python -m pip install -e '.[dev]'` and
`python -m PyInstaller --onefile --name recall --collect-all textual standalone.py`.
The package workflow tests and builds Linux and Windows on PRs, then publishes
ZIPs and SHA256 checksums when a `v*` tag is pushed.
