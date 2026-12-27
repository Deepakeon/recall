# Recall

Browse local Bash and Zsh history, copy an entry, or run it after confirming. Requires Python 3.11 or newer.

## Install and run

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
recall
```

Use ↑ and ↓ to select a row, ← and → to scroll, and Esc to quit. Run `recall docker` to start with a search. The search field starts focused. Type to search and use ↑ and ↓ to move through results while typing. Clear the field to restore recent commands. Press **Ctrl+C** to copy the selected command. Recall uses pbcopy on macOS or wl-copy, xclip or xsel on Linux. If the clipboard is unavailable, Recall displays the full command for manual copying. Press Esc to return to the results. Search accepts fragments and typos. Stars indicate bookmark status.

Each row shows a category based on its first executable. Tab to the category picker, press Enter, and use the arrow keys to choose a category. Search still applies within that category. Choose **All categories** to clear the filter. Recall recognizes common Git, container, JavaScript, and Python tools. Unknown commands and unsupported wrapper syntax appear under **Other**.

Press **Ctrl+B** to save or remove the selected bookmark. Run `recall --saved` to browse and search saved commands. Bookmarks remain available there after a command leaves shell history. Usage counts reflect the current history files.

Press **Ctrl+R** to preview the selected command. Press Enter to confirm or Esc to cancel. Recall closes the browser before running the command in your configured shell in the current directory. It inherits your current environment and terminal. Shell-local aliases and functions may be unavailable in the new shell process.

On Ubuntu Wayland, install the `wl-clipboard` package to make `wl-copy` available. On X11, install `xclip` or `xsel`.

Run `recall --stats` to print one line per distinct command, with the most-used commands first. Each line starts with the count. Ties show the most recent command first. Add a search query or `--saved` to narrow the report.

## History and privacy

On launch, Recall refreshes a plaintext SQLite index at ~/.recall/history.db from ~/.bash_history and ~/.zsh_history. Only commands flushed to disk appear. Counts include occurrences in both files. Timestamped records use Bash or Zsh timestamps. Otherwise file modification time and line order approximate recency across shells.

Recall works offline. It skips common token, password and API key assignments, authorization headers and some secret-bearing flags before indexing. This is best effort. Bare credentials, custom variable names and multiline commands can slip through. Bash history without timestamps can represent multiline commands as separate lines. Use Recall only if storing a local copy is acceptable. To clear the index, quit and delete the database. Remove sensitive entries from shell history before reopening.

## Development

Install with `python -m pip install -e '.[dev]'`, then run `python -m pytest` and `python -m mypy recall.py`. Tests use temporary synthetic history.
