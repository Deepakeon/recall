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
