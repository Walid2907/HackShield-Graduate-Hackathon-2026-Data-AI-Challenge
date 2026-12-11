---
description: Run /next milestone after milestone until done, blocked, or the limit
---
Run the /next workflow repeatedly, one milestone at a time, until one of these happens:
- all milestones tagged [MUST] and [ADV] are checked,
- a milestone fails its checks after 3 attempts,
- you need a decision from me (ambiguity, paid API, big download, new service),
- you have completed $ARGUMENTS milestones (default: 3).

Rules:
- One commit per milestone so each can be reverted alone.
- Never delete, skip or weaken a test, a validator or a check to make something pass.
- Never change the expected results of the 4 synthetic cases or the held-out eval labels.
- Skip [BONUS] milestones unless every [MUST] and [ADV] one is done.
- Before starting each milestone, re-read PLAN.md (it may have changed).

At the end: milestones done, commits, open problems, current status of the 4 cases,
and the 3 parts of the code I should read first to be able to defend them.
