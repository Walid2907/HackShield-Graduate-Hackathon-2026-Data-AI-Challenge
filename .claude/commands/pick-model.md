---
description: Discover the Gemini models my free AI Studio key can use, benchmark them on our tasks, pick the best per role
---
Goal: choose which model each LLM role uses, from evidence, within the free tier.
Never print, log or commit the API key. Read it only at runtime from the environment
(`GEMINI_API_KEY`, loaded from `.env` by the script, never by you).

1. Write `eval/model_bench.py` (if it doesn't exist) that:
   - lists available models with `GET https://generativelanguage.googleapis.com/v1beta/models`
     (key from env), keeps those supporting `generateContent`, drops embedding, image-generation,
     TTS and audio-only models, and records which accept image input;
   - throttles itself to stay under free-tier limits (start at 5 requests/min per model,
     back off on HTTP 429 and record it as a rate-limit event, never as a model failure);
   - runs each candidate through LiteLLM (`gemini/<model>`) on 3 role tasks, using only
     `eval/dev/` and the synthetic dev cases, never `eval/heldout/`:
     a. **arbiter**: EvidenceStore JSON in → Decision JSON out with mandatory citations
        (score: valid JSON, schema-valid, 0 invented citations via our validator, matches
        expected decision/route);
     b. **vision**: describe damage zone + severity for a rendered PNG of each sample SVG
        (score: zone and severity match `expected-evidence-store.json`) — only for
        image-capable models;
     c. **letter**: French letter from a Decision (score: mentions decision, amount, clause ids,
        no fraud accusation — rule checks, no LLM judge);
   - measures per model and role: score, schema errors, regenerations, invented citations,
     mean and p95 latency, 429 count, estimated cost if it were paid;
   - writes `results/model-benchmark.json` and `results/model-benchmark.md`.
2. Run it. Show me the table.
3. Pick per role: highest score with 0 invented citations; ties → lower latency; prefer a
   cheaper/lighter model when the score gap is under 5 points. Prefer stable models over
   preview ones (stricter limits, may change).
4. Write the choice to `config/models.yaml` (role → model id, plus a fallback per role).
   Code reads this file; env var `LLM_MODEL_<ROLE>` overrides it. Offline mode stays the
   default for `make test`; LLM tests are marked `@pytest.mark.llm` and run with `make test-llm`.
5. Add the benchmark result and the reason for each choice to `docs/decisions.md`. Commit
   (check the key is nowhere in the diff first).

If the key is missing or invalid, stop and tell me what to put in `.env`.
Extra instructions: $ARGUMENTS
