# PQE #4 — hard-gate calibration, 2026-12-17
Pinned parent: ce25b624b6fb8717285dc1502463a850967b859a (PR #2, not merged main).
Red: 11 failing / 1 passing adversarial scenarios. Green: 27 focused tests including all 12 new adversarial tests. Full local replay: 86 passed, 3 skipped (Chromium, PostgreSQL and axe unavailable). Browser download failed. These are scoped command receipts, not release acceptance or signoff.
Root fixes: require distinct executed receipts, reject incomplete checks and selectors, disallow opaque failure with filtered evidence, forbid GO with any check FAIL, require positive minimum test count, delete stale JUnit before execution. No threshold weakening.
Reproduce in isolated Python environment with project test dependencies: python -m pytest -q tests/test_hard_gate_adversarial.py; python -m pytest -q. Run baseline by applying only new tests to the pinned parent; run candidate with all changes.
Owner review, CI, real browser/PG/axe execution and merge are outstanding. No external service deployed. No gates marked closed.
