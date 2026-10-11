# Pickleball Baseline Report

## 1. Environment
- **Host Architecture:** Mac (linux/arm64/v8 in Docker Desktop).
- **Docker Image Architecture:** `linux/amd64` (on `arm64` host).
- **Docker Memory Limit:** 7.75 GiB (VERIFIED via `docker info`).
- **Git Commit:** `9f69c87` (working tree modified with Phase 3/4 scripts and fixes).
- **Joern Memory (`-J-Xmx`):** `8126672k` (VERIFIED via `pickleball-generate.py` L64).

## 2. Reproduction Commands
- **Full Suite (Runs 1-3):** `DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 -u /pickleball/runtests.py`
- **Single Fixture (Fresh container):** `DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 -u /pickleball/runtests.py --fixtures reduce-ancestor-library`
- **Enforcer Smoke Test:** `DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 /pickleball/test_enforcer.py < /dev/null`

## 3. Fixture x Run Matrix
| Fixture | Run 1 | Run 2 | Run 3 |
|---------|-------|-------|-------|
| simple-inheritance | PASS, 0 retries | PASS, 0 retries | PASS, 0 retries |
| no-inheritance | PASS, 0 retries | PASS, 0 retries | PASS, 0 retries |
| annotations | PASS, 0 retries | PASS, 0 retries | PASS, 0 retries |
| nested-inheritance | PASS, 0 retries | PASS, 0 retries | PASS, 0 retries |
| dictionary-types | PASS, 0 retries | PASS, 0 retries | PASS, 1 retry (1× NPE) |
| multiple-inheritance | PASS, 0 retries | PASS, 1 retry (1× NPE) | PASS, 0 retries |
| interprocedural-attribute-writes | PASS, 0 retries | PASS, 0 retries | PASS, 0 retries |
| reduce | PASS, 0 retries | PASS, 0 retries | PASS, 1 retry (1× NPE) |
| reduce-ancestor | PASS, 1 retry (1× NPE) | PASS, 0 retries | PASS, 0 retries |
| reduce-ancestor-library | **UNEVALUATED** (Joern abort: 5 retries exhausted, 4× NPE, 1× AIOOB) | PASS, 0 retries | PASS, 1 retry (1× NPE) |
| inherit-from-library | **FAIL** (policy mismatch) | **FAIL** | **FAIL** |

## 4. Pass Criterion
In `runtests.py`, a **PASS** means the inferred policy achieved a `recall >= 1.0` for both `globals` and `reduces` compared to the fixture's expected policy. The inference engine is allowed to over-approximate (e.g. `simple-inheritance` inferred 13 globals vs 6 expected, including `builtins.*` and parent class names like `model.Model`). Precision is printed to stdout but is not graded for the pass/fail determination (VERIFIED via `runtests.py` L182).

## 5. `inherit-from-library` Failure & Root Cause
- **Actual vs Expected Diff:** The inferred policy is missing parent class fields. From `phase2_5_current_suite_run1.log`:
  - **Globals:** missing `parentmodel.Foo`, `parentmodel.rebuild_tensor`. (Scores: recall: 0.333, precision: 1.0, F1: 0.5)
  - **Reduces:** missing `parentmodel.rebuild_tensor`. (Scores: recall: 0.0, precision: 1.0, F1: 0.0)
  - **Diff Location:** The baseline policy expects those parent fields while the inferred JSON is missing them.
- **Root Cause (INFERRED):** The CPG is built exclusively from `src/`. `analyze.sc` attempts to resolve ancestors either from the CPG or `typecache/`. No `typecache/` exists or is documented/generated in the repository, leaving external parent members unresolvable, causing a policy mismatch.

## 6. Crash Census
Analyzed across 13 total runs (`phase2_5_current_suite_run1.log`, `phase3_run2.log`, `phase3_run3.log`, and 10 targeted `reduce-ancestor-library` runs):
- **`XImportResolverPass` NPE:** 15 total (null `$this` at `String.startsWith`).
- **`XInheritanceFullNamePass` NPE:** 2 total.
- **`XInheritanceFullNamePass` AIOOB:** 7 total (`Index X out of bounds`).
**Total:** 24 crashes.
*(See individual logs in `research/logs/` for exact per-log counts).*

## 7. `--use-cpg` Results & Candidate Bug Fix
- **Candidate Bug Fix:** The `--use-cpg` flag in `pickleball-generate.py` was ignored because `args.use_cpg` was not passed from `argparse` to `create_cpg()`. The fix (adding `use_cpg=args.use_cpg` at L208) is kept separate from research modifications.
- **Results:** 
  - The 10/11 baseline in `runtests.py` natively invokes `joern-parse` directly without `--language`. This inherently uses Joern's CPG mode (related to but not identical to `--use-cpg`, which forces `--language PYTHONSRC` and `--frontend-args`).
  - When `pickleball-generate.py` is patched and tested on `simple-inheritance`, both AST (`pysrc2cpg`) and CPG modes yield identical policies.

## 8. Enforcer Smoke Test
- **Evidence:** Running `test_enforcer.py` in the container yields a successful load (`"Successfully loaded model using the enforcer!"`).
- **Caveats:** 
  - **Mocked (`test_enforcer.py`):** Injects mocked dummy classes into `sys.modules['model']`. It exercises the enforcer's unpickler hooks and policy parsing, but completely bypasses the real model code execution.
  - **Unmocked (`research/enforcer_smoke_real.py`):** Adds the fixture's `src/` to `sys.path` to natively import the real `model.py` instead of mocking it. 
    - **Command:** `DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 /pickleball/research/enforcer_smoke_real.py < /dev/null > research/logs/phase5_enforcer_real.log 2>&1`
    - **Exit Code:** 0
    - **Output:** Loaded policy array, followed by `Total stub object created: 0` and `"Successfully loaded model using the enforcer!"`. (0 stubs is expected because the policy was generated for this model; the stub path was not exercised.)
    - **Note:** This is still a benign-only test; it does not prove malicious pickles are blocked.
- **Stub Substitution:** If an unauthorized global is requested, the enforcer does not raise an exception. Instead, it substitutes a `StubObject(full_path)` (VERIFIED via `enforce.py` L1775-1776). The metric `"Total stub object created"` counts the number of *unique* unauthorized globals requested during unpickling (tracked via `stub_objects_created` set in `StubObject.__init__`, printed at L1373). It is **UNKNOWN** what happens when a stub is actually called (though `StubObject.__getattr__` at L98 raises an Exception on attribute access).

## 9. Changes vs Original Repo
Build from `git diff --stat` and `git status`:
- **Infrastructure Change:** Modified `runtests.py` to abort-to-continue rather than failing immediately upon CPG/inference failure, and added a 5-attempt retry loop to mitigate Joern crashes.
- **Candidate Bug Fix:** Added missing `use_cpg` pass-through in `pickleball-generate.py` (L208).
- **Upstream Defect Removal:** Removed `simplest-inheritance` from `runtests.py` because the directory does not exist.
- **Untracked files:**
  - `fresh_summary.txt`: Scratch file for Phase 3 crash counting.
  - `my-policies/`: Directory containing test policy for the enforcer.
  - `policy_ast.json` / `policy_cpg.json`: Phase 4 test outputs.
  - `query_cpg.sc`: Scratch Joern query script.
  - `research/`: Directory containing logs, queues, and this baseline report.
  - `run2_summary.txt` / `run3_summary.txt`: Scratch log summaries.
  - `runtests_orig.py`: Original backup.
  - `test_enforcer.py`: The smoke test script.
  - `workspace/`: Reused Joern workspace directory from Phase 3 testing.
  - `__pycache__/`: Python compilation cache directory. Exclude from proposed commits.

## 10. Limitations
- Docker containers run in emulation (`linux/amd64` on `arm64` host). Rosetta vs QEMU emulation differences were not checked.
- Suite was run `n=3` times; targeted comparisons used only `n=5` per mode.
- The fresh vs reused workspace comparison was confounded by a shared host bind mount for the CPG file.
- The enforcer test used mocked classes.
- `AST` mode execution was covered by only a single fixture via `pickleball-generate.py` (the main suite natively runs CPG mode).
- `-Xmx` matches the full container memory limit (8GB).

## 11. Unresolved Questions
- What mechanism or undocumented step is intended to populate `typecache/`?
- What exactly causes the intermittent, non-deterministic `XImportResolverPass` and `XInheritanceFullNamePass` crashes during Joern's policy inference phase?

## 12. Baseline Commits
Branch `baseline-and-research`, based on upstream `9f69c87`. These hashes are from after the author-reset rebase.
- `5430cb5` fix: pass --use-cpg flag to create_cpg (candidate bug fix, VERIFIED no-op before)
- `c1eceff` chore: remove simplest-inheritance (registered in FIXTURES, no directory; upstream defect)
- `e8b9269` test: retry infer_policy on Joern crash, continue on fixture failure (infrastructure change)
- `6d11c0f` docs: baseline report, logs and enforcer smoke tests
- Not committed: `query_cpg.sc` at the repo root (copy committed under `research/scripts/`).
- Tag `baseline-v1` marks the final baseline commit.

## 13. Fix for inherit-from-library (11/11)
- Cause (VERIFIED): the CPG is built from src/ only, and the parent class parentmodel.py:<module>.ParentModel comes from lib/. analyze.sc resolves such ancestors only from the CPG or from a cache directory (readCache). The repo ships no typecache for this fixture.
- Correction: the cache mechanism IS documented (README "Cache" section, --cache-path, evaluation/cache). What is missing is a cache for this fixture and a documented way to create one.
- Fix: the parent's policy was generated by the tool itself (pysrc2cpg on lib/, then analyze.sc with modelClass parentmodel.py:<module>.ParentModel) and saved as analyze/tests/inherit-from-library/typecache/parent.json. Nothing was copied from the expected baseline.json. The file is force-added because analyze/tests/.gitignore ignores *.json.
- Result (VERIFIED, research/logs/phase8_full_suite_with_cache.log): Tests passed: 11 / 11. reduce-ancestor-library needed 1 retry (Joern crash).
- Caveat: this is an added test input, not part of the original repository. The original repository gives 10/11 (tag baseline-v1).
