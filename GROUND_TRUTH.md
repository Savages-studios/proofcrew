# proofcrew — Ground Truth

**Last verified:** 2026-12-09 (red-team fix pass — FATAL #9 empty/truncated chain, SERIOUS #35 quorum/CI, SERIOUS #36 screen gate: code changed, probes re-run, suite executed on this tree; head and PR state read from the GitHub API). Prior full verification 2026-11-09 (Pass 2 + D1 fix pass).
**Canonical branch:** main @ 6d07f95eee9a0a0586605098d77c9e0207591208 (verified via the GitHub API 2026-12-09; the 2026-12-09 fix pass lands on top of it via its own PR)

## What this repo is

ProofCrew: a multi-model verification pipeline — a planner model
drafts, two worker models execute in parallel (one web-grounded),
a screener model cross-checks, and an adjudicator resolves only
disagreements — emitting a SHA-256 hash-chained receipt file that
anyone can re-verify, plus an optional Ed25519 attestation over the
chain and deliverable, verified against a caller-pinned public key.
Built for the Nebius × NVIDIA Global AI Hackathon (Devpost), entered
by Savage individually. Public, MIT licensed. Covered by the
2026-11-08 estate audit (`ops-web-cluster.md`): core verified
fail-closed at 44/44 tests; the audit's defects were all on the
demo surface (D1, D2 below).

## Verified current state

- **Head (base of the 2026-12-09 fix pass):**
  `6d07f95eee9a0a0586605098d77c9e0207591208`, read from the GitHub
  API 2026-12-09. The earlier head claim (`b082236d…`, PR #12 era)
  is superseded.
- **Open PRs:** none at the 2026-12-09 API check. The quorum
  previously recorded as open PR #10 is **in the tree** at this head
  (`proofcrew/quorum.py`, `tests/test_quorum.py`) — the old
  "unlanded PR" record was stale in both directions: the code had
  landed, but nothing in the shipped path called it and CI never ran
  its tests. The 2026-12-09 fix pass wires it into the shipped
  `attest_receipts.py` CLI (`sign-quorum` / `verify-quorum`) and adds
  the positive multi-operator acceptance tests whose absence was the
  recorded condition for calling the quorum verified.
- **Tests (executed 2026-12-09 on this tree, post-fix):**
  `python3 -m pytest tests/ -q` → **89 passed**;
  `python3 -m unittest discover -s tests` → **80 tests, OK**.
  Baselines measured the same day pre-fix: 74 pytest / 70 unittest.
  The fix pass added 15 tests (5 receipt-chain completeness, 5 quorum
  — including positive acceptance and the CLI round-trip — and 5
  screen-gate). CI (`.github/workflows/signed-evidence.yml`) now runs
  **pytest**: unittest discover silently collects zero of the
  pytest-style quorum tests, which is why the counts differ and why
  the quorum's tests previously never ran in CI.

## Component-by-component state

- **`proofcrew/crew.py`** — VERIFIED. Planner → two parallel
  workers → screener → cross-verification → adjudicator. A review
  counts as agreement only if it explicitly says "agree"; anything
  else, including an unparseable review, escalates
  (`verdict_of`/`needs_adjudication`). The screener's
  `evidence_sufficient` gates worker B's citations only on an
  explicit `false`. **Screen gate (2026-12-09, SERIOUS #36 FIXED):**
  the screener also gates the work itself — `screen_passed` is true
  only when the screen explicitly passes both workers; a
  `pass: false` for either worker, or an unparseable screen,
  escalates the run to adjudication (the adjudicator receives the
  screen verdict and reworks the flagged work), and the final
  receipt records `screen_passed`. Before this fix a failed screen
  changed nothing downstream. All model calls go through the
  `ChatTransport` protocol — no direct network code here.
- **`proofcrew/receipts.py`** — VERIFIED. SHA-256 hash chain over
  canonical JSON; `verify_receipts` returns the list of problems
  (empty = valid); `load_receipts` parses strictly. **Completeness
  guards (2026-12-09, FATAL #9 FIXED):** an empty chain returns a
  problem (never valid), and a chain not ending in a terminal
  `final` receipt returns a problem — mirroring the attestation
  path's existing guards. Stated limit, in code and in the
  verifier's output: a prefix-truncation that still ends in a
  `final` receipt is undetectable from the unkeyed chain alone;
  only the signed attestation pins receipt count and terminal hash.
- **`proofcrew/quorum.py`** — VERIFIED (2026-12-09, SERIOUS #35
  FIXED). Multi-operator Ed25519 quorum: distinct pinned operators
  sign identical evidence; verification deduplicates by public-key
  fingerprint and accepts iff the valid count meets the threshold.
  Wired into the shipped path via `attest_receipts.py sign-quorum`
  / `verify-quorum`. Tests now include positive multi-operator
  acceptance (two distinct operators meet threshold 2, not
  threshold 3), tampered-deliverable rejection, and a CLI
  sign/verify round-trip, alongside the original rejection paths —
  and CI runs them (pytest, below).
- **`proofcrew/attestation.py`** — VERIFIED, fail-closed.
  Domain-separated Ed25519 signature over the receipt chain, the
  deliverable digest, and the signing key's id. Verification
  recomputes the expected statement from the **caller-pinned**
  public key — a key embedded in the package is never trusted —
  and rejects unexpected fields, bad signature length, and any
  statement mismatch. `load_attestation` rejects duplicate JSON
  keys and nonfinite values.
- **`proofcrew/signed_run.py`** — VERIFIED. Runs the crew, signs,
  then self-verifies the attestation before returning; a failed
  self-check raises. With no signing key configured the run is
  returned unsigned with `attestation=None` — labeled, never
  silently presented as signed (the web UI prints "Package is
  UNSIGNED" in that state).
- **`proofcrew/config.py`** — VERIFIED. Environment-only secrets;
  no key material in code (full-tree grep: no private keys). The
  default model IDs are the exact-case live IDs — planner
  `nvidia/Nemotron-3-Ultra-550b-a55b`, worker
  `nvidia/nemotron-3-super-120b-a12b`, screener
  `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` — and `tests/test_config.py`
  pins the defaults to the IDs documented in `.env.example`.
  Environment variables can still override every model ID.
- **`proofcrew/transport.py`** — VERIFIED. `TokenFactoryTransport`
  is the only model-call path (OpenAI-compatible Nebius Token
  Factory endpoint).
- **`proofcrew/tavily.py`** — VERIFIED. Optional grounding: with
  `TAVILY_API_KEY` unset, worker B runs ungrounded and the run
  reports `grounded_worker_b` accordingly — degradation is
  recorded, not hidden.
- **`run.py`** (CLI) — VERIFIED. Exit 2 with a named error when
  `TOKENFACTORY_API_KEY` is unset or the signing key is bad —
  fail-closed at both entry points. Writes `deliverable.md` +
  `receipts.jsonl` and self-checks the chain before exiting.
- **`verify_receipts.py` / `attest_receipts.py`** — VERIFIED
  standalone checkers. `verify_receipts.py` is standard-library
  only (imports `proofcrew.receipts` only); on an empty file it now
  prints `CHAIN INVALID` and exits 1 (pre-fix it printed
  `CHAIN VALID`, exit 0 — FATAL #9), and on a chain truncated
  before its `final` receipt likewise. `attest_receipts.py`
  additionally needs `cryptography` for Ed25519, and carries the
  quorum subcommands (`sign-quorum` / `verify-quorum`).
- **`app.py`** (demo web UI) — VERIFIED. Single in-memory
  last-run state behind a lock. **D2 FIXED by PR #11:**
  `POST /run` validates `Content-Length` before reading any body
  byte — non-numeric or negative → 400, over 64 KiB
  (`MAX_RUN_BODY_BYTES`) → 413 — where previously a bad value
  crashed the handler, a negative one hung it under the run lock,
  and an oversized one was buffered without bound. **D1 FIXED
  (this pass):** the server now binds loopback by default
  (`HOST` overrides), and `POST /run` is authorized by
  `authorize_run` before any state change or run work. With
  `PROOFCREW_RUN_TOKEN` configured, a valid token (the
  `X-ProofCrew-Token` header or the form's token field,
  constant-time compared) is required from every client. With
  no token configured, only a direct local request — loopback
  bind, loopback client, no proxy/tunnel forwarding headers —
  is accepted; forwarded, remote, and wide-bind requests are
  refused 403 with a named reason, because a tunnel makes a
  remote visitor indistinguishable from a local client at the
  address level. The viewing endpoints (page, deliverable,
  receipts, attestation of the last run) remain public by
  design — D1 was the spend surface, and the spend surface is
  what is gated. Exposure and closure were both proven against
  live servers (before: `0.0.0.0` listen + unauthenticated POST
  drove a real provider API call with the server's key; after:
  loopback listen, forwarded and wide-bind POSTs refused,
  token POSTs accepted, on three configurations).

## Reported, not re-verified this pass

- **Live runs:** two full runs against the Nebius Token Factory
  API (2026-10-30), each producing 8 receipts with a VALID hash
  chain; run #2 was web-grounded (Tavily) and adjudicated, with
  real citations. — REPORTED (2026-10-30 record; not re-executed
  2026-11-09; no spend was authorized for this pass).
- **Demo and video:** a public demo (recorded run #2) and an
  88-second demo video, verified live on 2026-10-30. — REPORTED;
  not re-checked this pass. The demo dies if the Oracle box or
  the tunnel dies.
- **The one live signed run** remains STAGED-ONLY per the PR #5
  filer's disclosure: execution needs an operator key + Nebius
  key + spend authorization. — REPORTED, carried forward.

## Known defects / honest gaps

- **D1 FIXED** — the demo bound `0.0.0.0` with `POST /run`
  unauthenticated (an open spend surface whenever reachable,
  including via the public demo's Cloudflare quick tunnel).
  Closed per the queue target (row 77): localhost bind by
  default + `/run` authenticated by the operator token
  whenever a request is not a direct local one. See the
  `app.py` component entry for the exact policy and proof.
  Operator note: exposing the demo through any tunnel or
  proxy without setting `PROOFCREW_RUN_TOKEN` leaves `/run`
  refusing forwarded requests — deliberately; set the token.
- **ProofCrew was never submitted to the hackathon** — verified
  first-hand 2026-10-30 (Devpost portfolio shows 0 projects; no
  confirmation mail exists). The submission task failed silently.
  A late-entry request was emailed to the hackathon manager on
  2026-10-31; no reply is recorded. The deadline (2026-10-30
  10:00 AM PT) has passed. (Historical record, carried from the
  previous GT; not re-checked this pass.)
- **No production signing key exists** or is claimed anywhere in
  this repo; fixtures are test-only.
- **FIXED 2026-12-09 (red-team pass):** FATAL #9 (standalone
  verifier blessed empty and prefix-truncated chains), SERIOUS #35
  (quorum dead code; its tests never ran under CI's unittest
  discover — CI now runs pytest and the quorum is wired into
  `attest_receipts.py` with positive acceptance tests), and
  SERIOUS #36 (the SCREEN stage recorded a failed screen but gated
  nothing — a failed or unparseable screen now escalates to
  adjudication). See the component entries above.

## What is NOT true

- The head is **not** `3db2fc19` (PR #4), **not** `f39bde74`
  (PR #5), and no longer `b082236d` (PR #12 era): the base head is
  the one at the top of this file, read from the API 2026-12-09.
- The quorum is **not** an unlanded PR: its code is in this tree,
  it is wired into `attest_receipts.py`, and its tests — positive
  acceptance included — run in CI under pytest.
- An empty or truncated receipt chain does **not** verify: the
  standalone verifier refuses both (the pre-2026-12-09 behavior
  blessed an empty file as `CHAIN VALID`).
- The screener is **not** advisory-only anymore: a failed screen
  escalates to adjudication; it does not ship the failed work.
- Model IDs do **not** have to be passed via environment to be
  correct: the code defaults are the exact-case live IDs (the
  pre-PR #5 gap is closed; overrides remain available). The old
  "casing must be passed via environment" line is retired.
- The suite is **not** 40 tests, not 51/50, and not 74/70: it is
  89 by pytest / 80 by unittest on this tree, both green (the
  difference is the 8 pytest-style quorum tests plus one
  pytest-collected helper-named function in `test_crew.py`, which
  unittest discover does not collect as tests).
- ProofCrew was **not** submitted to the hackathon (see gaps).
- A valid receipt chain does **not** prove the models' claims
  are true — it proves the recorded bytes were not altered
  afterwards. The attestation authenticates the designated key
  and the exact bytes: not model claims, not source truth, not
  settlement. `docs/SIGNED_EVIDENCE_EXPORT.md` states the same
  scope.
- The demo's spend endpoint is **not** open anymore: the
  pre-fix claim "the demo is not authenticated and not
  localhost-only" described D1 and is retired. What remains
  true: the tunnel URL is **not** a private surface for
  *viewing* (the page and the last run's artifacts are public
  by design), and a tunnel without `PROOFCREW_RUN_TOKEN` set
  cannot run the crew at all — runs are refused, not exposed.

## How to verify

- `python3 -m pytest tests/ -q` (with `requirements.txt`
  installed) → expect 89 passed at this head;
  `python3 -m unittest discover -s tests` → expect OK (80 tests;
  unittest discover does not collect the pytest-style quorum
  tests — CI runs pytest for exactly that reason).
- `python3 verify_receipts.py <receipts.jsonl>` → chain check,
  standard library only; an empty file and a chain truncated
  before its `final` receipt both exit 1 with `CHAIN INVALID`.
- Head check: `GET /repos/Savages-studios/proofcrew/git/ref/heads/main`.

## Estate rule

Update this file after any significant repo change. No claims without verification.
