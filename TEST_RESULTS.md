# Verification record

Date: 2026-12-31

- Python offline host tests: PASS (fake SDK; no network).
- GenLayer Direct Mode: 3/3 PASS, with mocked LLM responses. Covers the happy path, malformed output, immutable receipt and validator disagreement.
- SDK/linter: genlayer-py 49d0ef7e, genlayer-test 99643775, genvm-linter 75f024cc.
- GenVM runner bundle: v0.6.0-rc20; contract pins py-genlayer in its header.
- The GenVM linter's Python lint engine reported zero diagnostics using the locally resolved pinned SDK source. The full CLI check did not complete in this environment, so this is not a full CLI validation.
- No live deployment, transactions, public users or real consensus were tested. Direct Mode is not a network proof.

Reproduce with the commands in README.md. Direct Mode downloads the GenVM runner bundle on first use. Set GENVM_VERSION=v0.6.0-rc20 to reproduce the tested runner release.
