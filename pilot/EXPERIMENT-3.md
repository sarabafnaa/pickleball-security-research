# Experiment 3: how to run it

The rules are in sections 7, 8 and 11 of `preregistration.md` and in `amendments.md`. This page gives the order of the commands. When it was written, no published model had been loaded and no result existed. The scripts had been tested on files made for the tests only.

A real run (`--approved-run`) stops unless every open point in `data/exp3/settings.json` has a value, every value outside Round 8 names an approved amendment, and all inputs and scripts are committed.

| File | Purpose |
| --- | --- |
| `exp3.py` | Sample, download, selection, policies, loads, security tests and result files |
| `exp3_rules.py` | Load outcomes, retries, H3 and security categories. Loads nothing |
| `exp3_settings.py`, `data/exp3/settings.json` | The points that Round 8 left open, and the amendment each value rests on |
| `exp3_run.py` | Starts one container for each load, enforces the limits and removes it |
| `exp3_inside.py`, `exp3_worker.py`, `exp3_adapters.py` | Run inside the container: first process, observer, and how each library opens a file |
| `exp3_controlled_tests.py` | Records 53 operations, for point 22. Its policy file comes from `--print-policy` |
| `check_exp3.py` | H3 calculated a second time. Shares no code with `exp3_rules.py` |
| `exp3_report.py` | The report. Without results, every result is PENDING |
| `envs/exp3/` | Loading images. `build.sh` needs a lock file with hashes |
| `test_exp3.py`, `test_check_exp3.py` | Tests without Docker |
| `test_exp3_containers.py`, `test_exp3_libraries.py` | Tests with Docker and PickleBall's unchanged enforcer, on generated files |

## Tests

```
python3 -m unittest test_exp3 test_check_exp3
touch empty.txt && bash envs/exp3/build.sh exp3-plain empty.txt none
python3 test_exp3_containers.py
EXP3_LIBRARY_IMAGES=NAME python3 test_exp3_libraries.py
```

## Order of work

`MODELS` is a folder outside the repository, on a disposable Linux machine with Docker. Never use the author's computer.

1. **Images.** Build one for each library, as in `envs/exp3/README.md`. `data/exp3_config.json` names the machine, the highest memory limit, the limits, image names, versions and library commits. They are fixed before the first model file is loaded. `inference_inputs` is a folder on that machine with copies of PickleBall's `test-yolov11/zidane.jpg` and `test-pyannote/test.wav`.
2. **Sample.** `python3 exp3.py sample --approved-run`, then commit `data/h3_sample.csv`. It needs the traces, links and policies of Experiment 2.
3. **Selection.** Repeat the three commands until `select` says that the selection is locked. `fetch` gets only the next candidate of each group.

   ```
   python3 exp3.py clear  --approved-run --models MODELS --stage select
   python3 exp3.py fetch  --approved-run --models MODELS --stage select --max-gb 20
   python3 exp3.py select --approved-run --models MODELS
   ```

   **Portions.** `--max-gb` is the most data in the model folder at any time, and 2 GB of the disk always stay free. Each round handles what fits. `clear` removes the local copies that this stage needs no more, after their loads are recorded. Nothing original is lost: revision and SHA-256 are in the trace file, and `data/exp3_fetch_log.csv` names every copy that was saved or removed. Without `--max-gb`, `clear` keeps every possible or selected model until its loads under P4 and P6 are finished, also while one waits for a decision. `clear --max-gb N` removes files only until the folder is that small, and these models last. Use a smaller N than for `fetch`, if nothing more fits. `fetch` stops at once if Hugging Face answers 403 or 429, because that can be a limit. An interrupted command is started again and repeats no recorded load.

   A file that can no longer be downloaded is named by a person in `data/exp3_unavailable.csv`, with the columns `repository`, `file` and `note`. The scripts accept it only if the last try in the download log failed and the server said that the file is gone or needs an account or permission (401, 404, 410 or 451, or a 403 whose answer names the restriction), or if it kept failing for seven days. Any other 403 can be a request limit. The next candidate is then used. Commit the selection and the skips.
4. **Policies and loads.**

   ```
   python3 exp3.py policies --approved-run --models MODELS
   python3 exp3.py load     --approved-run --models MODELS
   python3 exp3.py time     --approved-run --models MODELS
   ```

   `load` and `time` work in portions too: `clear` and `fetch` with `--stage load` or `--stage time` before each round, until the command says that all loads are done.

   A file can need more memory than the limit. The load then ends as an infrastructure failure and waits for a decision. No limit can be above the memory of the machine minus 1 GB, or the commands stop. `highest_memory` is never raised. A load whose container reached it is not repeated: without a policy, the model is skipped, and under a policy, the group is left out of the registered H3 result. If another of our own limits stops a load, raise it for that model only, in `raised_limits` of `data/exp3_config.json`, commit, and record the cause as addressed. H3 is shown a second time with such loads as failed.

   `load` ends with a list of questions if a record does not settle something. A person answers in `data/exp3_reviews.csv`, with the evidence, and starts `load` again. A stored record is never overwritten.
5. **Security tests**, only with their own approval. Commit `data/security_tests.csv`, run `policies` again, which adds the policies for these files, then `python3 exp3.py security --approved-run --security-files FOLDER`.
6. **Results.** `python3 exp3.py report --approved-run`, `python3 check_exp3.py`, then the same `report` in a clean copy with the stored records, and `python3 exp3_report.py fill --repeat COPY --out REPORT.md`.

   A selected model that disappears before its loads is logged in the same way as in step 3, and never replaced. Its group leaves both H3 results, unless the missing loads are only those of other policies than P4 and P6. The report gives the number of such groups, and of candidates that were too large.

## Publisher groups

Two settings in `data/exp3/settings.json` belong together:

- **Without link rule 4** (`open_pairs` = `most-links`, `h3_status` = `exploratory`, Amendment 9, part F): the traces and links come from `data/exp2/first/` (`clean_traces.jsonl` and `links.csv`, calculation "most links"), for the sample, every held-out policy and the security tests. Every library with at least two groups takes part. The report gives numbers of groups and tables, and no verdict, test, interval or limit.
- **With link rule 4** (`all-linked`, `registered`): the groups come from `data/exp2/links.csv`. If that file has a first column `calculation`, the one with every open pair linked is used for every step (Amendment 8, part E), and H3 is calculated once.

## What a load can and cannot touch

One container for each file, without network and privileges, as user 10001, with a read-only file system. Only `/tmp`, `/root` and `/dev/shm`, which are in memory and limited in size, and the message queues can be written to. The scripts, the model file and the policy are mounted read-only. Memory, disk, processes, processors and time are limited. The container is removed after the load, and `exp3.py` removes leftovers of an interrupted run at the next start.

Two limits remain. The container shares the kernel of the machine, so malicious files need a machine that is thrown away afterwards. And the tested file runs beside the observer, as the same user, so a hostile file could write false events. For security tests, rely on the marker and on what the host sees, not on the events alone.
