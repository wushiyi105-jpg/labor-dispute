# Labor Dispute

Evidence preparation for the worker side: turn a statement, an evidence list and an event
timeline into an actionable **claim-evidence matrix**. Not a chat shell, not employer-side compliance.

## What it does

1. `intake` validates the case and computes claim amounts, requestable months, limitation days
   left and applicable checks — all deterministic.
2. `review` calls the runtime model for evidence gaps, remediation steps and wording; the output
   must pass seven gates. Without a configured model it fails loudly and writes nothing.
3. `confirm` verifies the input, hard-fact, model-output and final digests, then stores the record
   in SQLite (idempotent per case and input hash).
4. `export` renders JSON or a ten-section Markdown matrix.
5. Web UI: three steps (load case → review and edit actions → confirm and export).

## Gates

Key set, per-finding coverage, severity locked to the program baseline, claim-id sets matched
exactly, priority and dependency ordering, coverage of blocking/high/missing findings, and a
number/whitelist check that blocks promises such as "guaranteed win".

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m labor_dispute intake --input examples/labor-dispute-case.json --out facts.json
uvicorn labor_dispute.iface.web:app --reload
```

Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` to enable `review`. The sample is synthetic.
Results support evidence preparation only and are not legal advice.

## Author

Lucian Vale · GitHub @wuLucian Vale105-jpg · LoretaKlohs@outlook.com
