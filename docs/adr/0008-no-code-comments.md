# 0008 no code comments, ratchet

Status: accepted

## Decision
- No comments in tracked code (.py, .sql, notebook code cells, .yml/.toml, .env.example). Non-obvious decisions go in an ADR here. Hacks get an issue, not an apology comment. Tautologies and stale comments just get deleted.
- `scripts/comment_ratchet.py` counts comments per file against `comment_baseline.json`, and CI fails if a count is above or below the baseline. When you delete comments, run `uv run python scripts/comment_ratchet.py --update`. It refuses to raise the baseline.
- `.env.example` keeps its 2 lines for now, since a template without the comment explains nothing.
