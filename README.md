# ProcedureCycle

A standalone GenLayer Intelligent Contract for spotting circular prerequisites in written operational procedures. A synthetic example: backup must finish before restore, while restore must finish before backup. Neither step can start.

## Mechanism

`analyze(case_id, steps_json)` accepts 2–8 uniquely identified steps. Each validator independently extracts only explicitly mandatory before/after edges from the text. The contract compares the normalized edge sets, then deterministically returns a topological order or a concrete closed cycle. Ambiguous or malformed extraction yields REVIEW. Receipts are immutable within the caller's address namespace.

`get_receipt(owner, case_id)` returns the original steps, input SHA-256, extracted edges and result. Example input:

```json
[{"id":"backup","text":"Backup must finish before restore starts."},{"id":"restore","text":"Restore must finish before backup starts."}]
```

Expected when the extraction is agreed: CYCLE with a closed path. An ACYCLIC result applies **only to extracted edges**; it is not a formal proof the instructions are complete or executable. The model may miss a dependency or disagree. Text is public on chain; use synthetic, non-sensitive examples.

## Verify

Python 3.12+:

```bash
python -m unittest discover -s tests -p test_offline.py -v
python -m pip install -r requirements-dev.txt
python -m pytest tests/direct -q
genvm-lint check contracts/procedure_cycle.py
```

Offline tests use a fake SDK and include exhaustive three-node directed graphs. Direct Mode uses the official GenLayer test SDK with mocked model responses; it is not a live network deployment. The contract runner is pinned in the source header. No wallet, token transfer or deployment is included.

## Boundaries

No automatic repair or execution of procedures. Only caller-declared steps are analyzed. A hostile instruction may influence a model; independent consensus reduces but does not eliminate that risk. REVIEW or failed consensus is not approval. All supplied content and receipts are public if deployed.
