---
name: check-before-pr
description: Use before saying a change is done, before committing, or before opening or updating a pull request.
---

# Before a pull request

1. Run the CI checks for each side you changed (table in `AGENTS.md`). All
   must pass.
2. Model changed? Follow the `add-migration` skill.
3. Screen changed? Take before and after screenshots with throwaway data.
4. Read the whole diff. Remove debug output, commented-out code, unrelated
   formatting changes and anything you cannot explain.
5. No secrets, real emails or `.env` files in the diff.
6. Commit with `git commit -s` and a title that says what changed, in the
   imperative ("Cap the memory of each visdom instance").
7. The pull request description says what changed and why, in a few plain
   sentences, links the issue, and carries the screenshots. No tool
   attribution lines.
