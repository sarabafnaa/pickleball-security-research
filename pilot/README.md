# Experiment 1 scripts

Written and tested on made-up data only. At the first commit, none of these scripts had been run on `surveys/traced_models.csv`, and no metadata had been collected.

| File | Purpose |
| --- | --- |
| `export_p1.py` | Exports P1 from PyTorch 2.6.0 |
| `collect_hf_metadata.py` | Collects Hugging Face metadata. A bad reply for one repository is logged and does not end the collection |
| `exp1.py` | `prepare` builds the cleaned data, links and groups. `run` computes coverage, and the hypothetical-link scenarios in their own file, `link_scenarios.csv` |
| `repro.py` | Shared by all three experiments: hashes, `manifest.json`, environment records, the check that inputs are committed, and the comparison of two runs. `exp1.py` needs it |
| `test_exp1.py`, `test_repro.py` | Tests with known answers: `python3 -m unittest test_exp1 test_repro` |
| `test-output/` | Kept in the project files, not part of the first commit. A **test** P1 export with its provenance (not the recorded P1), the test report, the full test output for Python 3.9 to 3.14, and the evidence for the hypothetical-link scenarios |

## Python version

`collect_hf_metadata.py`, `exp1.py`, `repro.py` and the tests need Python 3.9 or later and nothing else. The tests pass on every version from 3.9 to 3.14. The P1 export is separate: its registered environment is Python 3.11 with PyTorch 2.6.0. Python 3.11 therefore covers every step.

## Order of work, once each step is approved

0. After formal approval by every author, enter Amendment 1 with its date in `pilot/amendments.md`. Then commit it with the approved preregistration, as `pilot/preregistration.md`, and the scripts, before any other step. This fixes the plan before metadata, labels or results exist.
1. Export P1 in its own environment, which nothing else uses:

   ```
   python3.11 -m venv p1env
   p1env/bin/pip download --no-deps torch==2.6.0 -d wheels
   p1env/bin/pip install wheels/torch-2.6.0-*.whl
   p1env/bin/python pilot/export_p1.py --wheel wheels/torch-2.6.0-*.whl --out pilot/policies/p1_core.json --final
   ```

   The test export used Linux x86_64 and Python 3.11. Other systems were not tested. If the script does not find 128 entries, it stops. Compare `entries_from_pytorch_sha256` with the test export's value, `461c6dd8b2f9b2bc0922fd91303833412bed99642b8e057a6cfd1d0b9e7c2b8d`: equal values mean the same names.
2. Collect metadata: `python3 pilot/collect_hf_metadata.py surveys/traced_models.csv --collect --out pilot/data/hf_snapshot`

   - Save the screen output as `pilot/data/collection-log.txt`. The repository ignores files that end in `.log`.
   - A cut connection, HTTP 429 or a server error is tried up to 4 times. After that, or after another HTTP error, a reply that is not JSON or a reply with an unexpected structure, the repository is recorded as `unavailable` with the reason. The collection continues.
   - The last line gives the number of unavailable repositories. Check it before going on.
   - `hf_metadata.json` is written only at the end. The snapshot is complete only if the screen shows `Wrote` and its SHA-256.
   - If the script is stopped earlier, the folder holds only the model cards read so far, and the last one may be cut off. File hashes are not kept. If it is stopped during the last write, `hf_metadata.json` may be cut off too. Move the folder out of `pilot/data/`, keep it, and start again from the first repository. The script cannot continue a stopped collection, and it refuses a folder that already exists.
3. `python3 pilot/exp1.py prepare --approved-run --trace surveys/traced_models.csv`
4. Read the model cards. Copy `rule4_candidates.csv` to `rule4_decisions.csv`, and add four columns: `decision_labeller_1` and `decision_labeller_2` (`yes` or `no`, given separately), `final_decision` (`yes`, `no` or `unresolved`), and `resolution` (how a first disagreement was settled, otherwise empty). A final `yes` needs both labellers to agree; if they still disagree after discussion, write `unresolved`. That makes no link, and the pair is listed in the results. Add rows for statements the list missed. The source is `card`, `name` or `base_model`, and the evidence must be its exact words. A `base_model` match is only a signal: a yes there also needs a yes on a card or name statement for the same two repositories. The script stops while a final decision or a resolution is missing. Then repeat step 3, which writes the links and groups.
5. Commit P1 and everything in `pilot/data/`. The run refuses to start otherwise.
6. `python3 pilot/exp1.py run --approved-run --trace surveys/traced_models.csv --core59 evaluation/weights-only/weightsonly.json`

Step 6 rebuilds every prepared file and stops if one differs. It also stops if the trace file is not the frozen one, if row or repeat counts are wrong, if P1 is a test export, if an input is not committed, or if a held-out repository or linked copy is in training.

7. Label causes in `pilot/data/cause_labels.csv`, one row per repository and permission that P4 misses. Take `test_case`, `repository` and `permission` from the P4 rows of `missing_permissions.csv`, then add `cause_labeller_1`, `cause_labeller_2` and `agreed_cause`. Use exactly these columns. Two people label separately, then agree on one cause. Commit the file and repeat step 6. Never label inside `missing_permissions.csv`, because each run rewrites it.
8. Show that the run can be repeated. In a second clean checkout of the same commit, repeat step 6. Then compare the two `pilot` folders: `python3 pilot/repro.py compare FIRST/pilot SECOND/pilot --experiment exp1`. It stops if a commit, input, policy or output differs, or if a file changed after its run. A different environment is only noted. `python3 pilot/repro.py verify pilot` checks one folder against its manifest.

`manifest.json` has one entry per experiment, so a later experiment does not overwrite the entry of Experiment 1.

## Rules

Every rule the scripts use is in the preregistration. `test_exp1.py` checks that the fixed values, causes, record-file columns and output files in the script appear in it. It cannot check that the wording and the logic mean the same, so that part was reviewed by hand.
