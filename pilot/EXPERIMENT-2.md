# Experiment 2: how to run it

The rules are in `preregistration.md` and `amendments.md` (Amendments 1, 2 and 4). This page only gives the order of the commands. Every step that collects data, traces files or calculates coverage needs the author's own approval first.

When this file was first committed (30 December 2026), no Experiment 2 listing, model file, coverage or rescue result existed. The scripts had been tested on made-up data only.

| File | Purpose |
| --- | --- |
| `data/exp2/settings.json` | The value of every open rule, with the amendment it rests on. `exp2_settings.py` explains them and stops a real run without them |
| `exp2_listing.py` | Reads the public listing and selects repositories (Amendment 4, A) |
| `exp2_collect.py`, `exp2_trace.py` | File hashes, model cards, and imports. Files are parsed and never loaded |
| `exp2_policies.py`, `envs/policy-generation/` | The static policies, made with PickleBall's own analyzer |
| `exp2_labelling.py` | One offline page for each person who decides link rule 4. Refuses to compare until every file is in |
| `exp2.py` | Links, groups, coverage, rescue and the registered decision |
| `check_exp2.py` | The same calculation written separately. It imports nothing from `exp2.py` |
| `exp2_report.py` | Tables, figures and a draft of the results section, from the result files only |
| `exp2_feasibility.py` | How often each decision is possible for given sample sizes. Uses no data |
| `test_*exp2*.py` | Tests on made-up data. `test_exp2_chain.py` runs all steps below against a made-up server |

Python 3.9 or later, and nothing else, except for tracing (Docker) and the policies (see `envs/policy-generation/README.md`).

## The route that is used (Amendment 9)

Link rule 4 is not decided by people. Steps 1 to 3 below are done as written. The analyzer ran out of memory for the settings case (part J). Then, instead of steps 4 to 7:

```
python3 pilot/exp2_cards.py fetch      # the model cards are not in the repository (Data Note 1)
python3 pilot/exp2_first.py groups --approved-run
# commit all inputs, then in each of two clean copies of that commit:
python3 pilot/exp2_first.py run --approved-run --core59 evaluation/weights-only/weightsonly.json
python3 pilot/check_first.py --pilot pilot --core59 evaluation/weights-only/weightsonly.json
python3 pilot/repro.py compare FIRST/pilot SECOND/pilot --experiment exp2
```

`exp2_first.py` calculates everything with the fewest and with the most links and gives no decision. `check_first.py` repeats it with separate code. Whoever has seen the groups or the results can no longer label.

## Order of work

`WORK` is a folder outside the repository, `IMAGE` a Python image named by its digest.

1. **Listing.** Text only, no account, all four libraries on one date.

   ```
   python3 pilot/exp2_listing.py collect --approved-run
   python3 pilot/exp2_listing.py select --approved-run
   python3 pilot/exp2_collect.py files --approved-run
   python3 pilot/exp2_collect.py snapshot --approved-run
   ```

   The first complete read of the listing is the sample. If `collect` stops before that, start it again: it begins with the first query, and the pages of the broken read stay in `listing_interrupted/` and are never used. After a complete read it refuses to start. Every page is stored as it arrived, so a fault in `select` is corrected in the script and `select` is repeated.

   `snapshot` goes on where it stopped. Start the same command again, at least one hour later.

2. **Tracing.** Only on a disposable Linux machine, never on the author's computer. One file at a time is downloaded, read in a container without network, and deleted. The command goes on where it stopped. While it says that files are still open, start it again, at least one hour later. A file is given up only after 5 such attempts, each made while another file could be downloaded and traced (Amendment 4, B.4).

   ```
   python3 pilot/exp2_collect.py trace-each --approved-run --image IMAGE --models WORK/one-file --out WORK/traces.jsonl
   python3 pilot/exp2_collect.py merge --approved-run --inputs WORK/traces.jsonl --out pilot/data/exp2/traces.jsonl
   ```

3. **Policies.** Four libraries were generated before Amendment 4 was approved and are kept unread. `confirm` checks and copies them unchanged. The Transformers settings policy is generated with `exp2_policies.py generate --approved-run`. If a generation is interrupted, that counts as one of the 5 attempts, and it is repeated in a new copy of the repository.
4. **Links.** `python3 pilot/exp2.py prepare --approved-run` lists the statements and stops. Then:

   ```
   python3 pilot/exp2_labelling.py make --out WORK/pages
   python3 pilot/exp2_labelling.py receive --received WORK/received --labeller 1 --file SAVED_FILE --code CODE
   python3 pilot/exp2_labelling.py follow-up --received WORK/received --out WORK/second
   python3 pilot/exp2_labelling.py combine --received WORK/received --out WORK/decided
   ```

   If first answers differ, `combine` writes `discussion-12.html` for labellers 1 and 2, and `discussion-23.html` for 2 and 3. Each is received with `--kind discussion --labeller 12` or `23`, then `combine` is repeated with a new folder.

   `CODE` is what the page showed when the answers were locked, and is sent before the file. Labeller 1 is the author and hands in first. Received files are never replaced. Copy `rule4_decisions.csv` to `pilot/data/exp2/` and `first-answers.json` to `pilot/data/exp2/labelling_counts.json`. `PRIVATE-answers.json` is not published. Then repeat `prepare`.
5. **Commit** all inputs. The run refuses to start otherwise.
6. **Run**, then repeat steps 6 and 7 in a second clean copy of the same commit.

   ```
   python3 pilot/exp2.py run --approved-run --core59 evaluation/weights-only/weightsonly.json
   ```

7. **Check and report.**

   ```
   python3 pilot/check_exp2.py --pilot pilot --core59 evaluation/weights-only/weightsonly.json
   python3 pilot/repro.py compare FIRST/pilot SECOND/pilot --experiment exp2
   python3 pilot/exp2_report.py --pilot pilot --core59 evaluation/weights-only/weightsonly.json --repeat SECOND/pilot --out WORK/report
   ```

## What a result can show

Coverage compares lists of names. It does not show that a model loads, that it works, or that an attack is blocked.
