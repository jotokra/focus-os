# Focus OS — Kanban Board

Canonical in-tree roadmap for Focus OS.

## Worker Reading Order

1. `AGENTS.md`
2. `.docs/frozen/SUPERPROMPT.md`
3. `.kanban/README.md` (this file)
4. `.kanban/roadmap.md`
5. `.kanban/cards/<id>.md` for the active card
6. Sibling `<module>.md` docs for files you edit

## Rules

- One small verifiable card = one atomic commit.
- Update card frontmatter `status` (`todo` -> `in_progress` -> `done`) as work lands.
- Run `make check` before closing any card.
