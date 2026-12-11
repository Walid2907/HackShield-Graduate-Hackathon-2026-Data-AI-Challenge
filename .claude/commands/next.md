---
description: Implement the next unchecked milestone in PLAN.md, verify it, commit it
---
Read CLAUDE.md and PLAN.md. Take the first unchecked milestone (or milestone $ARGUMENTS if given).

1. Restate the milestone and its "Done when" in two lines. Re-read the subject sections it
   depends on.
2. Implement it in small steps. Write the tests first when the "Done when" is testable.
3. Verify, and fix until everything passes:
   - `make lint`
   - `make test` (all tests, not only the new ones)
   - the milestone's "Done when" check, run for real (show the command output)
   - if the milestone touches the decision path: `make run` on all 4 synthetic cases and
     compare with the table in CLAUDE.md
4. Run the `reviewer` subagent on the uncommitted changes. Fix every BLOCKER.
5. Tick the milestone in PLAN.md and append to `docs/decisions.md` (what, deterministic vs
   probabilistic, one likely jury question + answer).
6. `git add -A && git commit -m "M<n>: <title>"` (check that no .env, image dataset or large
   file is staged first).
7. Report in max 6 lines: what changed, test/check results, anything I must look at.

Stop and ask me if: the same error survives 3 fix attempts, the subject is ambiguous, or the
milestone needs a paid API call, a large download (>500 MB) or a new external service.
