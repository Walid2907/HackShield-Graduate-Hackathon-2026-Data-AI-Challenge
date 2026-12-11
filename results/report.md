# VeriClaim -- mini eval bench (M11)

**Dev set only.** The 4 cases below are `data/synthetic-dataset`'s only labeled cases -- the same ones used throughout development, not a separate held-out set. No rule, threshold or prompt in this codebase was tuned against a different, unseen dataset. Said plainly here rather than presenting these numbers as held-out generalization (see PLAN.md M11, docs/limits.md).

## Decision & routing (4 labeled cases)

- Decision accuracy: 100%
- Route accuracy: 100%
- Fraud-risk bucket accuracy: 100%
- Invalid-citation rate: 0% (must be 0%)
- Mean per-claim latency: 0.98 ms (deterministic, offline, in-process Python -- no LLM/network call in this run)

| claim_id | decision | route | fraud_risk | citations |
| --- | --- | --- | --- | --- |
| CLM-SYN-001 | covered | automatic | low | ok |
| CLM-SYN-002 | undetermined | human_review | unknown | ok |
| CLM-SYN-003 | undetermined | fraud_review | high | ok |
| CLM-SYN-004 | not_covered | automatic | low | ok |

### Fraud-risk confusion matrix (expected x predicted, 4 cases)

| expected \ predicted | low | unknown | high |
| --- | --- | --- | --- |
| low | 2 | 0 | 0 |
| unknown | 0 | 1 | 0 |
| high | 0 | 0 | 1 |

## Perturbations (dev-set variations of CLM-SYN-001, not a separate held-out set)

| perturbation | decision | route | error_states | result |
| --- | --- | --- | --- | --- |
| removed_attachment | undetermined | human_review | - | PASS |
| shifted_date | covered | human_review | - | PASS |
| invented_citation | undetermined | human_review | citation_invalid | PASS |

## Known limits (see docs/limits.md)

- No separate held-out evaluation set this session -- every number above comes from the same 4 cases used during development.
- Precision/recall/F1 for fraud are not computed at n=4; the confusion matrix above is the honest representation at this sample size.
- Latency is measured on deterministic, offline, in-process Python with no LLM or network call -- not representative of a future LLM-enhanced pipeline's latency.
