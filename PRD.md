# Recall CLI — Product Requirements

## Problem and goal

Developers often remember what a command did but forget its syntax. Recall helps them find and copy a previously used command in under five seconds without leaving the terminal.

## Core experience

Run `recall` to browse history or `recall docker` to start with a query. Show each distinct command once, alongside its usage count and bookmark status.

Use Ctrl plus a letter for actions on a selected command. Ctrl+C copies, Ctrl+R previews the command for execution, and Ctrl+B toggles a bookmark. Use the arrow keys to select a result and Esc to exit. If clipboard access fails, show the full command for manual copying. Run a command only after the user confirms the preview.

Use `recall --saved` to browse bookmarks and `recall --stats` to see the most frequently used commands.

## Search behavior

Rank exact and prefix matches above fuzzy matches. Break ties by frequency, then recency. With an empty query, show recent commands first.

For a small set of common tasks, expand plain-language queries using local aliases. For example, `recall "start local server"` should find `python -m http.server 8000` if it appears in history. If nothing matches, offer to clear the query. Never invent a command.

## Two-hour build plan

- **0–20 min** — Parse Bash and Zsh history in Python. Skip entries with recognizable secrets before storage or display. Pattern matching can miss sensitive values.

- **20–40 min** — Aggregate identical commands in SQLite. Refresh counts from history on launch so reopening Recall preserves bookmarks without inflating counts.

- **40–70 min** — Build the CLI with Typer, the keyboard interface with Textual, and fuzzy search with RapidFuzz.

- **70–90 min** — Add ranking, bookmarks, usage statistics and clipboard support.

- **90–105 min** — Add intent aliases and test common phrases against sample history.

- **105–120 min** — Run pytest, benchmark search and package the CLI for a demo.

## Acceptance tests

- Measure search after indexing 10,000 synthetic entries. Target under 100 ms for 95% of queries.

- Find and copy a known command within five seconds, including a search with a typo.

- Reopen Recall and verify that bookmarks persist and usage counts stay unchanged for identical history.

- Verify that sample token and password assignments never reach SQLite or results. Confirm history browsing and copying work offline and never execute an entry. Verify that canceling the run preview leaves the command unexecuted and confirming runs only the previewed command.

## Future scope

Defer semantic search, project filters, command explanations, reusable templates and shell shortcuts until the core retrieval experience meets its targets.
