# Preregistration: value of static analysis for pickle loading policies

29 December 2026 · Sara Bafna

**Status: FORMALLY APPROVED on 29 December 2026 by every author named in section 12.** Formal approval of the methodology is not permission to start any work (section 12). No coverage result has been computed.

Section 12 is the approval checklist, with separate fields for the methodology approval of each author and for each authorization to start work.

**Research question:** How much does static analysis contribute to safe ML model deserialization beyond permissions obtained from a small shared library policy and previously observed benign models?

**Intended contribution:** measuring the incremental value of static analysis beyond a shared permission core and learned pickle permissions, under publisher-level hold-out. The contribution is this measurement. Static policies, learned policies, shared allowlists and combinations of static and dynamic analysis all existed before.

To our knowledge, based on a bounded search on 27 December 2026, prior work has not measured the additional benign-model coverage that static analysis provides over a shared core and learned pickle permissions under publisher-level hold-out. This describes what that search found. It is not proof that no such study exists.

**Closest related work found in a bounded search**

- **DeseriGuard** (Zhang et al., NDSS 2024) builds class allowlists for Java by static analysis and compares them with a tool that learns from benign workloads. The learned tool produced false alarms for 8 of the 12 evaluated vulnerabilities. DeseriGuard produced none. The two policies are of different types: the learned tool permits call paths, and DeseriGuard permits classes. The false alarms were found by manual analysis and hand-made objects, not on held-out data. This study therefore does not claim to be the first to compare static and learned deserialization policies.
- **Re-Moat** (Digregorio et al., arXiv 2026) builds an allowlist of system actions by observing benign models, with manual review, and compares it with PickleBall. It does not work on pickle imports.
- **Fickling’s allowlist** (Trail of Bits, 2025) lists imports collected from 3,000 pickle files, with manual review. It is the closest work to P4 that we found. It is one global list and is not compared with a static policy.

In the text we read, none of the three measures what static analysis adds to a shared core plus learned permissions, and none describes holding out whole publishers. The search was bounded and incomplete. Not every paper was read in full, and not all related work has been verified.

**Hypotheses**

- **H1 (Experiment 1):** within a test case, adding permissions learned from other publishers raises import coverage of an unseen publisher’s repositories by at least 10 percentage points over the shared core, with newly covered repositories in at least 2 publisher groups.
- **H2 (Experiment 2, primary):** adding static analysis covers held-out models that the core plus learned permissions miss.
- **H3 (Experiment 3):** for a given policy, coverage and real loading disagree in fewer than 10% of publisher groups, and covered models load more often than uncovered ones. H3 is tested separately for P4 and for P6, on held-out models that load without a policy.

P4 contains P1, so P4 can never score lower than P1, and “better than the core” alone would be almost impossible to refute. H1 therefore states a minimum gain and a minimum spread, and it fails if either is missed. Section 8 gives the exact rules for H1 and H3, and the thresholds that decide H2.

Each hypothesis can fail, and a failure will be reported in the same detail as a success.

## 1. What was known before registration

The design was not made blind to all data, so this section lists what had been seen.

- **Published results.** In the PickleBall paper, `weights_only` loads 0 and PickleBall 46 of 95 models across Flair, PyAnnote, YOLOv5 and YOLOv11.
- **Cache against benchmark.** The cached PyTorch policy was compared with the union of all 16 benchmark baselines. This inspired the trimming rule for P3.
- **Package counts.** Repositories were counted by the top-level packages they import beyond the PickleBall allowlist file. This showed that 140 `training_args.bin` files import Transformers classes, so low P1 coverage is expected there.
- **Structure.** File names, repository names, tags, duplicates and row formats were inspected to write the rules below.
- **Seen while revising this draft.** Test-case sizes were recounted from names, tags and file names. The format of import statements was checked, and repeated rows were compared. This showed that four import statements name `__main__`.
- **Trace file, first check (“B1”), seen while testing the scripts.** Repository names, tags and file names of the YOLOv5 and Ultralytics cases were read to compare two counting rules. This confirmed 2 repositories from 1 publisher and 10 from 8, before merging. None lists a training-state file. That comparison was case-sensitive, so it could have missed names with other capital letters, such as `Optimizer.pt`. A second pass over the same copy checked only line endings and the number of fields per row. All 1,703 lines have Windows line endings.
- **Trace file, second check, seen before approval.** The names, tags and file names of the 10 Ultralytics repositories were read again to settle whether Bingsu’s repositories are linked to the official ones (section 5). This showed that `Ultralytics/YOLOv8` and `ultralyticsplus/yolov8s` share the file name `yolov8s.pt`, that the two Bingsu repositories share no eligible file name with any other publisher, and which names and tags mention YOLOv8.
- **What both checks touched.** Each time, the whole public trace file was downloaded temporarily, including its import fields, because it cannot be fetched in part. The first copy was saved to a temporary folder and deleted afterwards. The second was held in memory only. The import fields passed through the program’s memory while lines were split, and were then dropped. They were not printed, saved, counted by content or compared.
- **Allowlists, seen while testing the scripts.** A test copy of P1 was exported from PyTorch 2.6.0. It has the expected 128 entries, plus 3 added spellings. It was compared with the 59-entry file, which has 3 names that PyTorch 2.6.0 does not allow: `torch.TypedStorage`, `torch.UntypedStorage` and `torch.nn.serialization._get_layout`. P1 was not compared with any trace.
- **One benchmark baseline, seen while testing the scripts.** The first 500 characters of `evaluation/policies/baseline/flair.json` were displayed to learn the file format, and displayed once more to write this entry exactly. They show the policy key `flair/models/sequence_tagger_model.py:<module>.SequenceTagger` and eight complete `globals` entries, with a ninth cut off after `fl`: `torch.nn.backends.thnn._get_thnn_function_backend`, `torch.backends.cudnn.rnn.Unserializable`, `flair.embeddings.token.FlairEmbeddings`, `flair.models.language_model.LanguageModel`, `pathlib.PosixPath`, `flair.embeddings.token.CharacterEmbeddings`, `flair.embeddings.FlairEmbeddings` and `gensim.models.keyedvectors.Word2VecKeyedVectors`. These are permissions that benchmark Flair models need, so they are prior knowledge about the Flair case. No rule was changed because of them.

**Eleven further disclosures, added on 29 December 2026, before formal approval**

*None of these is a result of this study.* No experiment has been run, no model has been loaded and no policy has been tested. Each entry says where the information came from:

- **Code inspection:** read in PickleBall's fork, including its configuration files, in a library's source code or in its published package requirements, without running it.
- **Publication:** reported by the PickleBall authors from their own experiments, and not reproduced here.
- **Calculation:** worked out from planning counts and made-up rates, without study data.

The hypotheses, thresholds and rules of this document were written by 27 December 2026. Observations first made on 28 or 29 December therefore could not have influenced them. Where something did influence the design or the code, the entry says so.

1. **Six YOLOv5 permissions (code inspection, 29 December).** The first 300 characters of `evaluation/policies/baseline/yolov5.json` were displayed. They show the policy key and six complete names: `yolov5.models.yolo.DetectionModel`, `models.common.SPPF`, `torch._utils._rebuild_tensor_v2`, `yolov5.models.common.Bottleneck`, `torch.HalfStorage` and `yolov5.models.common.Concat`. A seventh was cut off after `models.yo`. These are permissions that benchmark YOLOv5 models need, so they are prior knowledge about the YOLOv5 case.
   *Influence:* none on the hypotheses, thresholds or rules, which are older. The four YOLOv5 names appear in none of the scripts. The two PyTorch names are in the P1 test export, which was made from PyTorch 2.6.0 on 27 December.
2. **Four models reported to load with PickleBall's policies (code inspection, 29 December).** Comments in `evaluation/enforcement/load_time.py` say that these files load with PickleBall's policies. This is a statement by the PickleBall authors and was not tested here.
   - YOLOv5: `keremberke-yolov5m-smoke/best.pt`
   - YOLOv11: `Bingsu-yolo-world-mirror/yolov8l-worldv2.pt`. The repository `Bingsu/yolo-world-mirror` is in the Ultralytics test case, so this is prior knowledge about a model that Experiment 3 could select.
   - PyAnnote: `pyannote-wespeaker-voxceleb-resnet34-LM/pytorch_model.bin`
   - Flair: `flair-chunk-english-fast/pytorch_model.bin`

   *Influence:* none on the hypotheses, thresholds or rules, which are older. The names appear in none of the scripts. Experiment 3 selects models by the fixed order in section 8, not by name.
3. **Names of 19 benchmark Flair models (code inspection, 29 December).** `evaluation/enforcement/loadflair.py` lists them, without any result.
   *Influence:* none from the names, which appear in none of the scripts. The loading scripts themselves did influence the code: the Experiment 3 code opens models and checks inference in the way that PickleBall's scripts for the four libraries do.
4. **First names in PickleBall's cache files (code inspection, 29 December).** The first two names of each list were displayed to learn the file format. The use of the cached PyTorch policy for the P3 trimming rule is a separate, earlier observation, disclosed above.
   *Influence:* the format was used to write the code that reads and writes cache files. The names were not used for any rule.
5. **Published results for each library (publication, known by 27 December).** PickleBall loads 17 of 18 Flair, 10 of 14 PyAnnote, 4 of 12 YOLOv5 and 15 of 51 YOLOv11 models. On the other 12 libraries, `weights_only` loads all 157 models and PickleBall 155. The published policies allow 767 to 1,816 globals and 61 to 64 invocations. Fourteen of the 16 allow exactly 61 invocations, Flair one more and PyAnnote three more.
   *Influence:* **these results did inform the design.** The planning roadmap used them to choose the four pilot libraries, to question how much static analysis adds to the cache, and to separate coverage from real loading. The thresholds are the authors' judgments (section 8). We found no record that they were derived from these figures.
6. **PickleBall's enforcer (code inspection, 27 and 29 December).** `enforce.py` was read, not run. For a denied function or class name, it creates a stand-in object and continues. This led to a prediction: the number of clean policy blocks (section 7) may be close to zero for P1 to P6. A number near zero would show how this enforcer denies names. It would not show that the policies have no effect.
   *Influence:* **this reading did inform the design and the code.** The rules for stand-ins, load categories, security outcomes and proof that the enforcer handled a load (sections 7, 8 and 11) were written with this knowledge. So were the Experiment 3 recorder and its tests. The outcome categories were not changed to make the number of clean policy blocks larger.
7. **Library source code (code inspection, 27 and 28 December).** There were two separate inspections.

   *27 December, before Round 8 was written.* The source code of YOLOv5 7.0.14 and Flair 0.15.1 was read to understand how they call `torch.load`. YOLOv5 7.0.14 relies on PyTorch's default loader, and Flair 0.15.1 sets `weights_only=False`.
   *Influence:* **this inspection did inform the design,** namely the loading rules for Experiment 3 in section 11.

   *28 December, after Round 8 was written.* To plan a possible extension of Experiment 2, the source of Flair, Ultralytics, YOLOv5, PyAnnote, fastai, SetFit, Coqui TTS, Stable-Baselines3, SpeechBrain, BERTopic, `huggingface_hub` and joblib was read, to see what their saved files contain. For example, Ultralytics and YOLOv5 checkpoints store the model object, and Flair and PyAnnote files include objects of their own library.
   *Influence:* the 28 December inspection had none on the design, which is older. It did shape a separate draft that proposes more libraries. That draft has not been adopted, and nothing from it is used here. If it is proposed again, this reading must be disclosed with it.
8. **Feasibility calculations (calculation, 28 and 29 December).** The decision rules were applied to the expected sample in section 3 and to made-up rates.
   - Experiment 2: one of the three required libraries is expected to qualify. If three libraries had 7, 5 and 5 publisher groups, a true rescue rate of 20% would lead to "helps" in about 23% of cases.
   - Experiment 3: with 7 groups and no disagreement, the upper limit for D is 34.8%, so H3 cannot be supported. With 61 fixed groups, 3 that the enforcer did not process are enough to rule out support.
   - A limited look at public documentation for more publishers found six outside contributors named in Flair's tutorials: `stefan-it`, `AmaliePauli`, `sabiqueqb`, `LucasFerroHAILab`, `dchaplinsky` and `redewiedergabe`. Whether they have eligible repositories was not checked.

   *Influence:* none on the hypotheses, thresholds or rules. The calculations did inform a planning decision of 29 December: keep the four libraries, and look for more publishers within them. The earlier calculations behind the 60-group and 61-group figures are part of the design and are shown in section 8.

   *Disclosures 9 to 11 are source inspections of 27 December, made before Round 8 was written.* They show what the code and configuration say. They are not experimental validation: no model was loaded, no container was built, and neither the analyzer nor the enforcer was run for them. The only related execution in the project records is the test export of P1 on the same day ("Allowlists" above). It ran PyTorch 2.6.0 to list its allowlist and loaded no model.

9. **PyTorch 2.5.0 and 2.6.0 (code inspection, 27 December).**
   *Inspected:* the source code of both versions, for the loading behavior of `torch.load` and the `weights_only` allowlists.
   *Learned:* from version 2.6.0, `torch.load` uses PyTorch's own `weights_only` loader by default. That loader does not use Python's `pickle` module, so it can skip PickleBall's enforcer without an error. The setting `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1` does not override code that asks for `weights_only=True`. The 2.6.0 allowlist has at least six names that 2.5.0 does not have (section 6). Names that PyTorch generates at run time were not compared.
   *Influenced:* the loading rules in section 11, namely the explanation that opens them, rule 8 (native loading reported separately and never called P1) and rule 9 (the actual loader verified for every load). For P1 in section 6, it influenced the rules that P1 is always named as the PyTorch 2.6.0 list and stays the same whichever version loads a model.
   *Did not influence:* the choice of PyTorch 2.6.0 for P1. The first draft of this preregistration, written before this inspection, already defined P1 as the PyTorch 2.6.0 allowlist, to be exported from `_get_allowed_globals()`, and stated that PyTorch 2.6.0 allows 128 entries. The records do not show how that figure was obtained or by whom. The test export made later on 27 December returned 128 entries. It is a separate, later check and not the source of the figure in the first draft.
10. **PickleBall's analyzer (code inspection, 27 December).**
    *Inspected:* the cache handling in `analyze/analyze.sc`. The planning roadmap of 27 December already records how entries are merged.
    *Learned:* the analyzer reads every file in the cache folder. It adds a cache entry only when a class or one of its parents matches the key of the entry, and then adds the whole entry, never a part of it. This was read from the code and has not been confirmed by a run in this study.
    *Influenced:* the construction of P5 in section 6. Its cache holds one file with the single key `torch/nn.py:<module>.Module`, mapped to P1, and the other cache files are left out. P1 is also added explicitly, because the entry might not match. The cache is checked before any P5 policy is generated.
11. **PickleBall's Dockerfiles and PyAnnote's requirements (code inspection, 27 December).**
    *Inspected:* the PyTorch versions in PickleBall's Dockerfiles, and the published package requirements of `pyannote.audio` 4.2.0.
    *Learned:* the enforcer images install PyTorch 2.5.0, and the images of the four libraries build on them without fixing the library versions. `pyannote.audio` 4.2.0 requires PyTorch 2.8.0 or later, so a rebuilt image would probably not keep 2.5.0. No image was built to check this.
    *Influenced:* in section 11, the choice of PyTorch 2.5.0 as the default loading version for the four libraries, and the rules for exceptions to it (rules 3 to 6).

**Not computed:** the coverage of any policy on any held-out model, publisher or fold, and any learned policy.

**Overlap with PickleBall’s benchmark.** The git history says traces from the benchmark models were added to the trace file. Results on the four original libraries are therefore not independent of PickleBall’s own tuning.

**Changes already in the fork.** The fork is compared with Columbia’s PickleBall at commit `9f69c87`. Two original files were changed before registration, on 10 October 2026. We found no record of explicit approval for these edits. They are kept as they are and disclosed here.

**`pickleball-generate.py` (commit `5430cb5`).** One added line forwards the `--use-cpg` option to the step that builds the code graph.

- *Original:* the option is accepted but has no effect. The code is always parsed with `pysrc2cpg`, which gives a syntax tree only.
- *Fork:* with the option, the code is parsed with `joern-parse`, which gives a full code property graph. Without the option, both versions run the same command.
- *Effect:* the same direct command with `--use-cpg` can produce a different policy in the fork and in the original.

**`runtests.py` (commits `c1eceff` and `e8b9269`).** This script only runs PickleBall’s own small test cases.

- *Retries:* policy generation gets up to 5 attempts per test, where the original makes 1. Only an analyzer run that ends with an error is repeated. A policy that is generated but wrong is not. A test can therefore pass in the fork after an error that would stop the original script.
- *Failures:* the fork records a failed test and continues. The original stops at the first test whose code graph or policy cannot be generated, and prints no total.
- *Test list:* the fork removes the fixture `simplest-inheritance`, which the original lists although it has no folder. The fork therefore lists 11 tests and the original 12.

The file `analyze/analyze.sc` and everything under `enforce/`, `evaluation/` and `scripts/` are identical to the original at that commit.

**The direct script and the main script are different.** The changed line in `pickleball-generate.py` runs only when that file is started directly. The main policy-generation script, `evaluation/generate-policies.py`, imports functions from that file but does not run the changed line. It takes the graph option for each library from `evaluation/manifest.toml`.

**The main script has its own retry behaviour.** It does not use the five-attempt loop of `runtests.py`. If the analyzer ends with an error and the library has the graph option on, the script builds the graph and runs the analyzer again, with no set limit on the number of attempts. If the graph option is off, it prints the error and moves on without retrying. Flair, PyAnnote, YOLOv5 and YOLOv11, the four pilot libraries, have the graph option off. The rule of 5 attempts in section 11 is therefore not provided by either script and needs its own code.

**Effect on this study.** Experiment 1 uses neither changed file. P2, P3 and P5 will be generated through `evaluation/generate-policies.py`, so neither fork change affects them.

**Fork test results.** The reported results are fork-only results. The original repository’s test outcome has not been independently established in this study. Because full logs for the three runs are unavailable, the reported pass counts are retained as historical fork reports and are not treated as independently verified results.

| Historical fork report | Tests passed | Conditions |
| --- | --- | --- |
| Run 1 | 9 of 11 | Up to 5 attempts per policy, shorter test list |
| Run 2 | 10 of 11 | Same |
| Run 3 | 10 of 11 | Same |

`inherit-from-library` failed in all three runs. In run 1, `reduce-ancestor-library` also had no policy, because all 5 attempts ended in errors.

**A separate result, 11 of 11.** A later fork run passed 11 of 11 tests. It is not comparable with the three runs above, because it used an additional cache file that the fork added on 11 October 2026, `analyze/tests/inherit-from-library/typecache/parent.json`. That file gives the analyzer the permissions of a parent class. The log of this run is in the fork and shows one repeated attempt.

**What a pass means.** A pass means that no expected permission was missing. It does not mean that the policy is tight: a policy that allows too much still passes.

None of these results is attributed to Columbia’s original repository, and none is used as evidence for H1 or H3. The original tests are not run in this study to settle the question.

**Known before Experiment 2.** Experiment 1 will reveal the import coverage of P1 and P4 on these repositories. Experiment 2 results on the same repositories are therefore reported separately from results on newly collected ones.

## 2. The three experiments

The experiments run in order, and each supports a different kind of claim.

|  | Experiment 1 | Experiment 2 | Experiment 3 |
| --- | --- | --- | --- |
| Purpose | Core against learned permissions | Value added by static analysis | Real loading and security validation |
| Policies | P1, P4 | P2 to P6, with P1 as reference | P1 to P6 |
| Data | Existing import traces | New traces with imports, builtins and invocations | Model files in isolated containers |
| Needs Joern | No | Yes | No |
| Loads models | No | No | Yes |
| Can support | Import coverage claims | Permission coverage claims | Compatibility claims, and security claims limited to the tests run |

**Experiment 1 measures import coverage only.** It does not measure complete policy compatibility or security. A covered model might still fail to load, and an uncovered model might still load, because PickleBall blocks an unlisted import only when it is used.

Experiment 1 has no go/no-go threshold for static analysis, because no static policy takes part in it.

## 3. Dataset and inclusion criteria

Experiment 1 uses one frozen file: `surveys/traced_models.csv` at commit `40520ea`, SHA-256 `d8cc95e9d94054f52d8b4c3a68d2e34a264d867a469b927c535a69b73143237e`. It has 1,703 rows.

**Reading the file.** Another researcher must obtain the same records, so the steps are fixed:

1. Read the file as UTF-8, one repository per line, and split each line on `|`. Line endings may be Windows (CRLF) or Unix (LF) and are not part of any field. The frozen file uses CRLF.
2. Field 1 is the repository name and field 2 the tags. The rest are repeating groups of file name, imports and extensions.
3. If the number of remaining fields is one more than a multiple of 3 and the last is empty, drop it. It is only a trailing separator.
4. Split imports on commas, trim spaces, and drop empty items. The order of imports has no meaning.
5. If a row lists the same file name twice, stop with an error, because no rule covers it.

These steps read all 1,703 rows.

**Import names.** Each traced import has the form `from X import Y` and is converted to `X.Y`, the form used in policies. Nothing else is changed: names from `__main__` are kept, and no aliases are merged. An import in any other form stops the script with an error.

**Test cases**

| Test case | A repository belongs if | Eligible files |
| --- | --- | --- |
| Flair | Tag `flair` | `pytorch_model.bin` |
| PyAnnote | Tag `pyannote` or `pyannote-audio`, or `pyannote` in its name | `pytorch_model.bin` |
| YOLOv5 | Tag `yolov5`, and no Ultralytics match | `*.pt` |
| Ultralytics | Tag `ultralytics` or `ultralyticsplus` | `*.pt` |
| Transformers settings | Contains `training_args.bin` | `training_args.bin` only |

Tags and repository names are compared in lower case, and file names exactly. Membership uses tags, repository names and file names only. It never uses the imports, which are the outcome being measured. If a repository matches both YOLO cases, it goes to Ultralytics.

The Transformers settings case holds training settings, not models. It is always reported separately and never averaged with the model libraries.

**Exclusions, each logged with its reason**

1. No traced files.
2. An eligible file with an empty import list, because its trace may be incomplete. The repository stays in if it has other eligible files. No eligible file in the five test cases is currently affected.
3. Training-state files, and `training_args.bin` in the four model test cases. A training-state file is one whose exact name is `optimizer` or `scheduler`, or starts with `rng_state` or `random_states`, followed by the extension `.pt`, `.pth`, `.bin` or `.pkl`.
   - *Exact names are file-name stems.* The stem is followed by one of the four extensions, and nothing else. `optimizer.pt` and `scheduler.pth` match. `optimizer` without an extension, `my_optimizer.pt` and `optimizer2.pt` do not.
   - *Names that start with a prefix.* Anything may stand between the prefix and the extension. `rng_state.pth` and `rng_state_0.pth` match.
   - *Upper and lower case:* matching is case-sensitive.

   | File name | Excluded as a training-state file? |
   | --- | --- |
   | `optimizer.pt`, `scheduler.pth` | Yes |
   | `rng_state.pth`, `rng_state_0.pth`, `random_states.pkl` | Yes |
   | `Optimizer.pt`, `Scheduler.pth` | No |
   | `my_optimizer.pt`, `optimizer2.pt` | No |

4. Matching repository with no eligible file: its tag or name matches a test case, but it has no eligible file, or none is left after items 2 and 3.
5. Duplicates, as defined in section 4.

**Unreadable rows stop the script.** A row that the reading steps above cannot parse is not skipped or excluded. Its line number, repository and reason are logged in `pilot/data/unreadable_rows.csv` and processing stops. Work continues only after the cause is found and any correction is recorded. No row is currently affected, including the four PyAnnote rows without a trailing separator. The metadata script also stops at such a row and prints its line number.

**Expected sample from metadata alone**

| Test case | Repositories | Publisher groups | Evaluable by publisher hold-out |
| --- | --- | --- | --- |
| Flair | 16 | 3 | Descriptive only |
| PyAnnote | 6 | 1 | No |
| YOLOv5 | 2 | 1 | No |
| Ultralytics | 10 | 7, may fall (section 5) | Yes, if at least 5 remain |
| Transformers settings | Up to 155 | Up to 119 | Yes |

The group counts anticipate the merging rules in section 5 and may fall further once file hashes are checked.

**Known gap: completely missing traces.** When tracing failed, the original script wrote no trace, so the file is absent from the data instead of appearing with an empty list. It also kept only one file when several in a repository had the same name. The trace file marks neither case.

- **Effect on results.** A repository can count as covered although one of its files was never traced, which overstates coverage. A missing file in a training repository can hide a permission, which understates P4. The net direction is unknown.
- **What “covered” means.** Every *recorded* eligible file is covered.
- **Main results are not adjusted.** No repository or file is counted as uncovered because its trace may be missing. All coverage figures and the H1 verdict use recorded eligible files only.
- **Separate report.** `pilot/results/exp1/possible_missing_traces.csv` lists these counts per test case: repositories in the trace file with no traced files; repositories whose current Hugging Face list has an eligible file name missing from the trace file; repositories whose current list has several eligible files with the same name; and repositories with no snapshot, split into those inside and outside the sample, because the metadata script visits only those inside it. The first count does not apply to the Transformers settings case, where membership needs a traced file. These are possible gaps, not confirmed ones, and no missing-trace rate is calculated from them.
- **Why no rate.** A rate needs an independent list of the repositories and files that should have been traced. The trace file cannot provide it, because it contains only what was recorded. Today’s Hugging Face pages cannot either, because files may have changed since tracing.
- **If such a list is found.** It must come from outside the trace file, show what existed when tracing was done, and be checked before use. It is then added by a dated amendment that fixes the calculation first. The survey metadata published with PickleBall is one candidate, but it has not been inspected.
- **What stays unknown.** Until then, the number of repositories and files that failed completely is unknown.

**Known gap: builtins.** No import string in the file names a builtin, although PickleBall’s own baselines include some. The tracer probably omitted them. Experiment 1 therefore cannot detect missing builtin permissions, and coverage may be overstated.

## 4. Duplicate repositories and models

Repeated rows are removed, while copies of the same model are kept together in one fold.

**Repeated repository rows.** Two rows are repeats if their repository names match in lower case. The file has 38 repeated names, each appearing twice.

To compare two repeats, turn each row into a set of pairs: the exact file name, and its set of import statements after the reading steps in section 3. The rows are identical if these sets are equal. The order of files and imports, tags and extensions are ignored.

- In 34 cases the rows are identical: keep the one that comes first in the file.
- In 4 cases they differ: exclude the repository, because the correct trace is unknown. These are `Helsinki-NLP/opus-mt-de-es`, `WizardLMTeam/WizardLM-70B-V1.0`, `julien-c/dummy-diff-tokenizer` and `pierreguillou/gpt2-small-portuguese`.

A script that finds other counts has a different reading of the file and must be corrected before going further. Comparing the raw text instead would wrongly show 34 differences, because imports are stored in arbitrary order.

**Copies of a model across repositories.** Two repositories in one test case are linked if any of these holds:

1. **Same file.** An eligible file in each has the same Hugging Face SHA-256. Every current file whose name, without its folder, matches a traced eligible file is compared.
2. **Same distinctive file name.** They share an eligible file name, ignoring upper and lower case. Generic names do not count: `pytorch_model.bin`, `best.pt`, `last.pt`, `training_args.bin`.
3. **Same repository name.** The part after the slash is the same in lower case, under different publishers.
4. **Stated relationship.** One repository’s name or card text says that it mirrors, converts or fine-tunes the other. An exact match in the card’s `base_model` field is a signal for review only and never links two repositories by itself. After such a match, a link still needs name or card evidence that one mirrors, converts or fine-tunes the other. Two repositories that only share a base model outside the test case are not linked. This rule does not apply to the Transformers settings case, where shared base models are nearly universal.

Links chain, so linked repositories form connected components: if A is linked to B and B to C, all three belong together, even if A and C have no direct link. Linked repositories stay in the data but always share a fold.

**Evidence for each link.** `pilot/data/links.csv` records both repositories, the rule, and the evidence: the matching hash, the matching name, or the exact words of the card or name for rule 4.

**Deciding rule 4.** The script lists every name or card statement that mentions another repository of the test case, and every exact `base_model` match, in `pilot/data/rule4_candidates.csv`. A yes on a `base_model` row is accepted only with a yes on a card or name statement for the same two repositories. The two labellers may add statements the list missed. Each then decides yes or no for every statement, the second independently and without seeing the first’s decisions. A link needs the agreement of both. If their independent decisions differ, they discuss the evidence and record the outcome. The final decision is the one both then agree on. If they still disagree, they record it as `unresolved` and no link is made. Both original decisions are kept, and the final decision is used. Every unresolved pair is listed in the results summary, with whether the two share a group for another reason. Leaving a pair unlinked could leak information if it is really a copy, so section 5 adds a sensitivity check. The script stops while a statement has no final decision or a disagreement has no recorded resolution. The evidence must be the exact words of the card, name or `base_model` field. Neither labeller looks at imports. The decisions are kept in `pilot/data/rule4_decisions.csv`.

**Hashes and cards.** They are read once from Hugging Face by a script run on an author’s own computer, for the 189 repositories in the five test cases only. The script reads the public model record and the README text. It never downloads model weights and uses no account token.

- The retrieval time and current revision are recorded. The traced revision is unknown, so a current hash may not match the traced file.
- If a repository or card is unavailable, the remaining rules apply and the gap is logged.
- The snapshot, links and group table are committed before any coverage is computed.

**Import lists are never used to link different repositories.** They are compared only between repeated rows of the same repository. Merging models because they need the same permissions would bias the test towards failure.

## 5. Splits

The primary split holds out one publisher group at a time, separately within each test case.

**Building publisher groups**

1. The publisher is the part of the repository name before the slash, in lower case. A repository in a test case without a slash stops the script, because no rule covers it.
2. Start with one group per publisher.
3. Merge two groups whenever section 4 links any of their repositories. Repeat until nothing changes.

**Expected merges**

- **Ultralytics and `ultralyticsplus` are linked by rule 2.** Both list `yolov8s.pt`. This takes the Ultralytics case from 8 publishers to 7 groups.
- **Bingsu is not linked on the evidence available before registration.** An earlier draft expected this merge and gave 6 groups, but recorded no evidence for it. Rules 2 and 3 find no match. The name `Bingsu/yolo-world-mirror` says it mirrors YOLO-World, which is not a repository in this test case. `Bingsu/adetailer` names no other repository. Hashes (rule 1) and cards (rule 4) have not been collected, and either could still create a link.
- **Other merges are possible.** The names of `lewiswatson/yolov8x-tuned-hand-gestures`, `keremberke/yolov8m-table-extraction` and `foduucom/stockmarket-pattern-detection-yolov8` contain “yolov8”, so the script will list them for the labellers. The first also has a `base_model` tag naming `Ultralytics/YOLOv8`. If any three of Bingsu, lewiswatson, keremberke and foduucom join the official group, 4 groups remain and the case gets no H1 verdict.
- Revai is expected to merge with a PyAnnote publisher, because it publishes a copy of a PyAnnote model.

The rules above decide the final groups, not these expectations. The table is fixed and committed before any coverage is computed, and the number of groups is never a reason to make or refuse a link.

**Why this grouping is used.** The primary grouping is determined only by the linking rules in section 4 and the evidence recorded for them. Its effect on H1 is not a reason for it. The effect was examined afterwards and is a methodological risk: with these 10 repositories, leaving a true copy unlinked can make H1 look supported when it is not. The hypothetical-link scenarios below show how large this risk could be.

**Primary: leave-one-publisher-group-out.** For each group, learn from all other groups in the test case and evaluate on that group. Every group is held out exactly once.

**Secondary: leave-one-model-out.** Hold out one repository with all its files, and learn from the rest. Linked copies are not removed from training here, so the result is deliberately optimistic.

**Sensitivity to unresolved pairs.** In the primary analysis, unresolved rule 4 pairs stay unlinked. If a test case has any, the analysis is repeated with every unresolved pair treated as linked, and its groups are rebuilt. This secondary analysis never replaces the primary result. The summary states whether it changes the H1 outcome.

**Hypothetical-link scenarios (Ultralytics only).** This is a second sensitivity analysis. It asks whether H1 would hold if publishers that the approved rules leave unlinked were really connected to the official group.

- **It does not change the primary method.** The primary result always uses the groups that the approved rules and evidence give. A scenario is never the primary result and never a decision that a link exists.
- **Every scenario is hypothetical** unless a matching hash, or the agreement of both labellers, establishes the link under section 4. An established link becomes part of the primary groups instead. A repository name alone establishes nothing.
- **Publishers.** Bingsu is the main case. The others are lewiswatson, keremberke and foduucom, because a repository name of each contains “yolov8”. The list is fixed here and does not depend on any result.
- **Scenarios.** All 15 combinations of these four publishers are generated by the script in the order below: one publisher first, then two, three and four, following the order Bingsu, lewiswatson, keremberke, foduucom. All are computed and reported, whatever their results. None is selected, reordered or left out because of its result. In each, every repository of the named publishers is linked to the group that holds `Ultralytics/YOLOv8`, on top of the primary links. Groups are rebuilt, and the primary split, learning and formulas are used unchanged. Unresolved pairs stay unlinked here.
- **Reported for each scenario:** the number of publisher groups; the coverage difference, Cov(P4) − Cov(P1); its change from the primary result; the number of newly covered publisher groups; and the H1 verdict. The full table is in the summary and in its own file, `link_scenarios.csv`. S0 repeats the primary result for reference.
- **Fewer than 5 groups, or fewer than 10 repositories:** H1 is reported as “not assessable” for that scenario. Its coverage figures are still shown, as description only.
- **Kept apart.** Hypothetical links exist only while a scenario is computed. They are never written to `links.csv`, `groups.csv` or `coverage_by_fold.csv`, and they never enter the primary analysis or the other sensitivity checks.
- **Already linked.** If the approved evidence has linked one of the four publishers, scenarios that give the same groups as another are marked as repeats of it and are not counted twice.
- **Conclusion.** The summary states how many different assessable scenarios give the primary verdict, names every one that does not, and gives the number that are not assessable. A scenario that is not assessable neither supports nor contradicts the primary verdict. If the primary analysis has no verdict itself, no scenario supplies one.

| Scenario | Publishers linked to the official group | Groups expected | Coverage difference (points) | Change from primary (points) | Newly covered groups | H1 verdict |
| --- | --- | --- | --- | --- | --- | --- |
| S0 | None: the primary analysis | 7 | Pending | Reference | Pending | Pending |
| S1 | Bingsu | 6 | Pending | Pending | Pending | Pending |
| S2 | lewiswatson | 6 | Pending | Pending | Pending | Pending |
| S3 | keremberke | 6 | Pending | Pending | Pending | Pending |
| S4 | foduucom | 6 | Pending | Pending | Pending | Pending |
| S5 | Bingsu, lewiswatson | 5 | Pending | Pending | Pending | Pending |
| S6 | Bingsu, keremberke | 5 | Pending | Pending | Pending | Pending |
| S7 | Bingsu, foduucom | 5 | Pending | Pending | Pending | Pending |
| S8 | lewiswatson, keremberke | 5 | Pending | Pending | Pending | Pending |
| S9 | lewiswatson, foduucom | 5 | Pending | Pending | Pending | Pending |
| S10 | keremberke, foduucom | 5 | Pending | Pending | Pending | Pending |
| S11 | Bingsu, lewiswatson, keremberke | 4 | Pending | Pending | Pending | Not assessable |
| S12 | Bingsu, lewiswatson, foduucom | 4 | Pending | Pending | Pending | Not assessable |
| S13 | Bingsu, keremberke, foduucom | 4 | Pending | Pending | Pending | Not assessable |
| S14 | lewiswatson, keremberke, foduucom | 4 | Pending | Pending | Pending | Not assessable |
| S15 | Bingsu, lewiswatson, keremberke, foduucom | 3 | Pending | Pending | Pending | Not assessable |

The group counts come from names, tags and file names only. They assume that no other link is found. The pending columns need coverage, which may not be computed before the start of Experiment 1 is authorized.

**What the scenarios can show.** For this test case, a scenario can weaken the H1 verdict but cannot turn “not supported” into “supported”. This is not true in general. It holds under three conditions:

1. **The test case has exactly 10 repositories.** With fewer, H1 is not assessable. With 11 or more it can fail. Example: 7 groups, two of them with 3 repositories and 1 newly covered each. The gain is (1/3 + 1/3) ÷ 7 = 9.5 points, so H1 is not supported. Linking two other groups that gain nothing makes it (1/3 + 1/3) ÷ 6 = 11.1 points, so H1 is supported.
2. **One training repository is enough to add a permission,** as in the main analysis. Linking then only removes training data for the linked groups and changes nothing for the others, so no repository becomes newly covered.
3. **The scenario only adds links** to the primary grouping.

*Reasoning.* Because of condition 2, linking never raises the number of newly covered groups. If that number is below 2 in the primary analysis, it stays below 2. If it is at least 2, the gain is already at least 11.1 points (derivation in section 8), so the primary verdict is “supported”. A primary verdict of “not supported” therefore always means fewer than 2 newly covered groups, and no scenario can change that.

**Two limits of this statement**

- It concerns the verdict only. The coverage difference itself can rise in a scenario, because fewer groups each count more.
- Scenarios S11 to S15 are expected to leave fewer than 5 groups, so H1 is not assessable in them whatever the coverage is.

**Minimum size.** A test case counts towards decisions only with at least 5 publisher groups and 10 repositories. Smaller cases are descriptive. A case with one group has no primary result.

Sizes are checked after all exclusions and merges, and before any coverage is computed. Ultralytics is close to the minimum, with exactly 10 repositories and at most 7 groups expected. If it no longer qualifies, it becomes descriptive. Experiment 1 is still reported, but makes no H1 claim about model libraries. The minimum is not lowered.

The publisher-group table is committed before any coverage is computed. No time-based split is planned, because the trace file has no dates.

## 6. Construction of P1 to P6

Each policy has two lists, globals and invocations. Experiment 1 uses the globals only.

| Policy | Exact construction | Changes per fold |
| --- | --- | --- |
| P1, core | PyTorch 2.6.0’s own `weights_only` allowlist, exported once to a file | No |
| P2, original PickleBall | Unmodified `analyze.sc`, run through `evaluation/generate-policies.py` with the cache directory specified by `cache_dir` in the original manifest, in the separate copy of the repository described below | No |
| P3, trimmed cache | Same script as P2, with a copied manifest whose cache directory holds the trimmed cache | No |
| P4, core + learned | P1 plus every permission requested by at least one training repository | Yes |
| P5, core + static | P1 plus the analyzer’s output, using a cache that holds only P1 | No |
| P6, core + learned + static | P4 plus P5 | Yes |

**P1 is not PickleBall’s allowlist file.** `evaluation/weights-only/weightsonly.json` has 59 entries, while PyTorch 2.6.0 allows 128. The file omits `builtins.set` and common data types such as `torch.float32`. Using it would make the core look weaker than the real loader.

- Export the list from `_get_allowed_globals()` in `torch._weights_only_unpickler`. Use it for both globals and invocations.
- Add the `__builtin__` spelling of each `builtins` entry, because older pickles use it and the enforcer compares raw strings.
- Repeat every coverage analysis with the 59-entry file as a sensitivity check. The file is used exactly as it is, without added spellings, and never as the primary P1.
- Record the PyTorch package file name and SHA-256, Python version and operating system. The export is expected to have 128 entries before the added spellings. If it does not, stop and record the reason before continuing.
- PyTorch 2.6.0 is used only to construct P1 and to apply the P3 trimming rule. The export runs in its own environment, which loads no model. The PyTorch version that loads models in Experiment 3 is selected separately (section 11).
- P1 is a fixed list of names derived from PyTorch 2.6.0. The same P1 is enforced whichever PyTorch version loads a model. The original PickleBall setup does not use 2.6.0 anywhere, and its enforcer images install 2.5.0.
- The allowlist differs between versions. Compared with 2.5.0, version 2.6.0 adds at least `builtins.set`, `builtins.complex`, `torch.uint16`, `torch.uint32`, `torch.uint64` and `torch._utils._rebuild_device_tensor_from_cpu_tensor`. P1 is therefore always named as the PyTorch 2.6.0 list.

**Manifests for P2, P3 and P5.** P2 uses the cache directory specified by `cache_dir` in the original manifest. P3 and P5 use separate copied manifests with their respective cache directories and output directories. The exact commands and resulting paths are verified during implementation. `evaluation/generate-policies.py` has no `--cache-path` option, so that option is not used with it.

**Separate repository copy for P2, P3 and P5 (point 18).** P2, P3 and P5 use a dedicated separate copy of the exact PickleBall repository commit. They therefore cannot overwrite the original PickleBall policies.

- Each policy has its own copied manifest and its own output directory, set by `policies_dir`. In the P2 manifest only `policies_dir` is changed, and `cache_dir` keeps its original value. In the P3 and P5 manifests `cache_dir` is changed too.
- The original cache inputs are preserved. The trimmed P3 cache and the P1-only P5 cache are made in new folders.
- For each policy, the repository commit, manifest, cache hashes, output paths and commands are recorded.
- It is verified that generating one policy cannot overwrite another policy’s outputs or the original repository’s policies.
- Each generated result is copied into `pilot/policies/` only after it has been verified.

**P2 inputs.** Library commits, source patches, model classes and ignored paths come from `evaluation/setup/` and `evaluation/manifest.toml`. Cache files are frozen by SHA-256.

**P3 trimming rule**

1. Apply the rule to `pytorch.json` and `transformers.json`. Copy `builtin.json` and `collections.json` unchanged.
2. For checking only, rewrite `__builtin__.` as `builtins.` and `/` as a dot.
3. Keep an entry if the rewritten name is in P1, or resolves to a Python class with PyTorch 2.6.0 installed.
4. Drop everything else, and store kept entries in their original spelling.

**P4 details**

- Learn within one test case only. Never pool across test cases.
- One training repository is enough to add a permission. As a sensitivity check, a permission is added only if at least two independent sources in the training data request it. Linked repositories count as one source, directly or through others, including through a held-out repository. Repositories from one publisher also count as one source, linked or not. An independent source is therefore the same as a publisher group in section 5.
- Training models are assumed benign. A malicious training model could add its own permissions.

**P5 details**

- Its cache holds only the key `torch/nn.py:<module>.Module`, mapped to P1. The other cache files are left out.
- P1 is then added explicitly, because the analyzer includes a cache entry only when a class matches it.
- **Generation route.** P5 uses the same generation procedure as P3, but with a cache containing only P1 permissions.
- **Command, to be verified during implementation.** It was read from the code. On 29 December it was run only as a software test, with a stand-in for the analyzer. It has not been run with the real analyzer. Inside the policy-generation container, from the folder `evaluation/`:

  ```
  python3 generate-policies.py <P5 manifest> --fixtures <library names>
  ```

  The P5 manifest is a copy of `manifest.toml` in which only `cache_dir` and `policies_dir` differ. `cache_dir` points to the folder with the P1 cache, and `policies_dir` to a separate output folder. The exact file names are fixed when the command has been verified, before Experiment 2.
- **Check of the cache, before any P5 policy is generated.** The folder holds exactly one file, because the analyzer reads every file in it. That file has exactly one key, the one above. Its `globals` and its `reduces` (invocations) each equal the P1 list, with nothing missing and nothing added. If the check fails, generation stops. The result and the file’s SHA-256 are recorded.

**Open item for Experiment 2.** The Transformers settings case has no entry in PickleBall’s manifest. Its library commit, path and class name must be added by amendment, using library source only, before Experiment 2 starts.

**Exploratory control, C1:** P4 plus every class in the library’s own package. If C1 rescues as many models as P6, static analysis offers no advantage over simply trusting the library’s classes. C1 does not affect any decision threshold.

**Exploratory reference, Fickling.** Fickling’s machine-learning allowlist may be reported beside P1 to P6 as an exploratory reference only. It does not affect any hypothesis, threshold or primary decision. Before any Fickling result is computed, its exact version, configuration, allowlist and evaluation procedure are fixed in a dated amendment in `pilot/amendments.md`.

**Overlap with our test files.** The same amendment documents whether the files used to train Fickling or build its allowlist overlap with this study’s test files, and how this was checked. If overlap cannot be ruled out, the result is labelled “potentially optimistic” and is not treated as an independent comparison.

Published results for Fickling disagree widely, possibly because different versions or modes were used.

## 7. Metrics and formulas

The scoring unit is the repository, and every publisher group has equal weight. This stops one publisher with many files from deciding the result.

**Coverage.** A file is covered when every permission it requests is in the policy. A repository is covered when all its eligible files are covered. G is the set of publisher groups, and R\_g the repositories in group g. The policy is always the one built without group g.

```latex
\mathrm{Cov}(P) = \frac{1}{|G|} \sum_{g \in G} \frac{1}{|R_g|} \sum_{r \in R_g} \mathbf{1}\left[\, \mathrm{req}(r) \subseteq P^{(-g)} \,\right]
```

**Headline result of Experiment 1.** P1 coverage is expected to be near zero, so the headline is Cov(P4), always shown with Cov(P1) and the headroom, 1 − Cov(P4). Headroom is the most that static analysis could add at the level of recorded imports. Complete traces may show more missing permissions, so it is not a limit on the Experiment 2 result.

**Leave-one-model-out coverage** uses the same formula and group weights, with the policy built without repository r instead of without group g.

**Static rescue rate (primary, Experiment 2)**

```latex
\mathrm{Rescue} = \mathrm{Cov}(P_6) - \mathrm{Cov}(P_4)
```

P6 contains P4, so this value cannot be negative. It must always be shown beside the number of permissions added.

| Metric | Formula or definition | Experiment |
| --- | --- | --- |
| Learned gain | Cov(P4) − Cov(P1) | 1 |
| Headroom | 1 − Cov(P4) | 1 |
| Leakage inflation | Cov(P4) under leave-one-model-out − Cov(P4) under publisher hold-out | 1 |
| Permission recall | Distinct permissions a repository requests that are in the policy ÷ all distinct permissions it requests, averaged like coverage | 1, 2 |
| Permission count | Globals and invocations, raw and with builtin spellings merged | 1, 2 |
| Learned-only gain | Cov(P6) − Cov(P5) | 2 |
| Cost of static analysis | Permissions in P6 but not in P4 | 2 |
| Analysis cost | Median minutes per policy, and number of retries | 2 |
| Held-out compatibility | Models that load and pass the inference check ÷ models tested | 3 |
| False blocking rate | Models that work without a policy but fail with it ÷ models that work without it | 3 |
| Coverage disagreement (D), separately for P4 and P6 | Publisher groups whose selected model is covered but does not load, or not covered but loads ÷ groups tested | 3 |
| Load overhead | Median load time with the policy ÷ without it, over 10 loads | 3 |
| Security outcome | Counts of tests in each of the five categories below, side by side | 3 |

**Models that load with stand-ins.** For held-out compatibility and the false blocking rate, a model that opens with stand-in objects (section 11) and passes the inference check counts as loading. The number of such models is always reported beside the result. The three load categories in section 8 are used here too.

**Reading leakage inflation.** It is reported for all groups, and separately for groups with at least 2 repositories, because it is always zero in groups with one. Part of the difference may come from the larger training set, so it is not purely leakage.

**Cause of each missing permission.** Assign one: library class, PyTorch class, third-party class, name mismatch, version change, or metadata added after creation. In Experiment 1, the permissions that P4 misses under publisher hold-out are labelled. P1 misses are listed without labels. Two people label independently, then agree on a final cause. Percent agreement and Cohen’s kappa are reported for each test case, from the labels given before discussion. The second labeller is still to be confirmed (section 12).

**Counting unit for causes.** The counting unit is one repository–permission pair within a test case. A permission missing from several files of one repository is labelled once and counts once in the agreement figures and in the counts of causes. How many files each pair affects is reported separately, as description only.

**Uncertainty.** Give counts beside every percentage. For test cases with at least 20 publisher groups, add a 95% interval from 10,000 resamples of publisher groups, seed 20261227. This is a percentile interval by nearest rank: the 250th and 9,750th of the 10,000 sorted values. Groups are drawn with Python’s `random.Random`, and the same draws are used for every metric in a test case. Smaller cases get no interval and no significance test. The number 20 is a reporting threshold, not a guarantee of precision. If every publisher group has the same value, the interval has zero width. This is not evidence of certainty, and the results state this beside the interval. Intervals describe variation between the sampled publisher groups, with the learned policies held fixed. They do not include variation from relearning the policies.

**Security scoring.** A test is blocked only if the policy refused the operation. An unrelated crash is inconclusive. Fewer permissions are reported as less granted privilege, never as proof of security.

**Outcomes recorded for each security test.** These seven are recorded separately:

1. Whether a name was denied.
2. Whether a stand-in was created.
3. Whether loading stopped because the stand-in was invoked.
4. Whether loading stopped for another reason.
5. Whether loading continued.
6. Whether inference passed.
7. Whether an attack effect was observed.

A stand-in is considered invoked when execution enters behavior implemented by the stand-in, including a call, attribute access, or special-method operation. The specific triggering operation and resulting enforcer behavior are recorded. An invocation counts as load-stopping only when it causes loading to stop. This definition is provisional. It has not been verified against every possible Python operation. It is checked against the actual enforcer implementation and with small controlled tests before Experiment 3 (section 12).

**Boundary of an invocation (point 22).** Creating a stand-in alone does not count as an invocation. The controlled tests cover calls, attribute access, special-method operations, and operations that fail in Python before reaching the stand-in. Each test records the triggering operation and the actual enforcer behavior. The final classification is set by a dated amendment based on these tests, before Experiment 3 begins. No such test has been run.

The model opened if neither 3 nor 4 applies.

**Security outcome categories.** Each test gets one category. An observed attack effect decides first.

| Category | When it applies |
| --- | --- |
| Not blocked | An attack effect was observed, whatever else was recorded |
| Clean policy block | The enforcer refused the operation without creating a stand-in, and no attack effect was observed |
| Load-stopping denial | Loading stopped specifically because a stand-in was invoked, and no attack effect was observed |
| Denied with stand-in, no attack effect observed | A stand-in was created, loading continued and did not stop later, and no attack effect was observed. Whether inference passed is shown beside it |
| Inconclusive | Anything else, including an unrelated crash. This includes a load that continues after a stand-in was created and then stops for another reason, with no attack effect observed (point 21) |

- A load-stopping denial is not a clean policy block, and it is not proof that an attack was prevented.
- A load that continues after a stand-in was created and then stops for another reason is counted neither as a clean policy block nor as a load-stopping denial. All seven observations are still recorded for it.
- “Denied with stand-in, no attack effect observed” is outside the clean blocked total, is never merged with a clean policy block, and is not interpreted as proof that the attack was prevented.
- The counts of clean policy blocks, load-stopping denials and denials with a stand-in are reported side by side in the same table, with equal prominence, together with the seven underlying observations. None of them is reported alone.

Stand-in substitution is not classified as a clean policy block. Blocking one name is not taken as evidence that the attack was prevented through all other possible names, including names that the policy allows.

**Disputed file.** The benchmark entry `twitter-roberta-base-sentiment.bin` is labelled malicious by PickleBall. Three later papers, Re-Moat, DITTO and ModelShield, report that a file with this name carries no malicious payload. It is kept in a separate category, **disputed**.

Until the repository, file path and SHA-256 are recorded and matched to the cited reports, this classification applies provisionally to the named benchmark entry only. No assumption is made that every paper discussing a file with the same name examined identical bytes.

- It is not counted as confirmed malicious or as benign, and it enters no total or percentage for either class.
- Its outcome under each policy is reported separately, with the reason for the category.
- Results that use PickleBall’s own totals state how those totals count this file.
- Its classification changes only through a dated amendment with new evidence.
- Its repository, file path and SHA-256 are recorded before Experiment 3.

## 8. Decision thresholds

The 10-point and 2-point thresholds are provisional until formal approval and fixed from then on. They are the authors’ judgments, not established standards.

| Decision | Rule |
| --- | --- |
| Data gate | At least 3 model libraries with 5 or more publisher groups and 10 or more repositories. Without this, no Experiment 2 decision is given |
| Static analysis helps | Rescue of at least 10 points in 2 or more model libraries, with rescues in 2 or more publisher groups in each |
| Static analysis adds little | Rescue of 2 points or less, and Cov(P4) of at least 95%, in every qualifying model library, each with at least 60 publisher groups |
| No benefit observed | Rescue of 2 points or less, and Cov(P4) of at least 95%, in every qualifying model library, but fewer than 60 publisher groups in at least one of them |
| Inconclusive | The data gate is passed, and none of the three rules above is met |
| Too narrow (a finding, not a decision) | One agreed cause explains 80% or more of missing permissions, counted as unique repository–permission pairs, not file occurrences. The cause used is the final one agreed after labeller review (section 7) |

**Order of the Experiment 2 decision.** The rules are applied in this order. T4 to T7 are the threshold labels used in the review.

1. **Data gate (T4).** Check that there are at least three qualifying model libraries.
2. **If T4 is not met,** report the results descriptively, without an Experiment 2 decision.
3. **If T4 is met, evaluate “static analysis helps” (T5).** This needs rescue of at least 10 percentage points in at least two qualifying libraries, with at least two publisher groups rescued in each. If these conditions are met, report “static analysis helps”.
4. **If T5 is not met, evaluate T6 and T7.** T6 is rescue of 2 percentage points or less and P4 coverage of at least 95% in every qualifying library. T7 is at least 60 publisher groups in every qualifying library.
   - T6 and T7 met: “static analysis adds little”.
   - T6 met but T7 not met: “no benefit observed”.
   - T6 not met: “inconclusive”.

The minimum of three qualifying model libraries applies to every Experiment 2 decision: “static analysis helps”, “static analysis adds little”, “no benefit observed” and “inconclusive”. None of them is assigned if it is not met.

**“Too narrow” is a separate finding.** It is reported alongside the Experiment 2 decision, only after T4 passes. It does not replace or override any of the four decision labels.

**Reading “static analysis helps”.** This is a practical effect-size rule, not a significance test. The number of libraries required stays at 2 however many are tested, so the results of all tested libraries are reported beside the decision.

**H1 verdict (Experiment 1).** A repository is newly covered if P4 covers it and P1 does not. Each qualifying test case gets its own verdict from the primary split:

| Verdict | Rule |
| --- | --- |
| Supported | Learned gain of at least 10 points, and newly covered repositories in at least 2 publisher groups |
| Not supported | Either condition fails |

- A learned gain of 2 points or less is also described as “little or no gain”. This describes the observed sample. It is not proof of the effect in the wider population.
- Test cases below the minimum size get no verdict, and verdicts are never pooled across test cases.
- Sensitivity checks never change the verdict. If the same rule gives another outcome under a sensitivity check, this is reported beside the verdict.
- Only a model library can support a claim about models. A verdict for the Transformers settings case applies to settings files only.
- The verdict describes the sampled publisher groups. It is not a significance test, and the interval is shown beside it where one exists.

**Limit of the 10-point condition in the Ultralytics case.** This was found by arithmetic after the H1 rule was set and before any coverage was computed. The rule and threshold are unchanged.

*Statement.* If a test case has exactly 10 repositories, 2 newly covered publisher groups always give a gain of at least 11.1 points. The 10-point condition is then met automatically, so it never decides the verdict. Only the condition of 2 publisher groups does.

*Derivation*

1. Let the test case have R repositories in N publisher groups. Group g has s(g) repositories, of which c(g) are newly covered.
2. P4 contains P1, so every repository covered by P1 is also covered by P4. The learned gain is therefore the mean share of newly covered repositories: gain = Cov(P4) − Cov(P1) = (1 ÷ N) × the sum of c(g) ÷ s(g) over all groups.
3. Suppose at least 2 groups are newly covered, and let two of them have a and b repositories. Each has at least 1 newly covered repository, so gain ≥ (1/a + 1/b) ÷ N.
4. For positive a and b, 1/a + 1/b ≥ 4 ÷ (a + b).
5. The other N − 2 groups hold at least 1 repository each, so a + b ≤ R − (N − 2) = R + 2 − N.
6. Together: gain ≥ 4 ÷ (N × (R + 2 − N)).
7. For R = 10, the product N × (12 − N) is largest at N = 6, where it is 36. So gain ≥ 4/36 = 1/9 = 11.1 points, for every number of groups.

The bound is reached by groups of 3, 3, 1, 1, 1 and 1 repositories with 1 newly covered in each group of 3.

*This is a property of small samples, not a general property of H1.* For R = 11, the product reaches 42 and the bound falls to 4/42 = 9.5 points. Groups of 3, 3, 1, 1, 1, 1 and 1 reach it, so 2 newly covered groups can then miss 10 points. In larger cases the 10-point condition matters more. In the Transformers settings case, with up to 119 groups, 2 newly covered groups can give less than 2 points.

*What this means for reading H1*

- For Ultralytics, “supported” means only that learned permissions newly covered repositories from at least 2 publisher groups. It must not be presented as passing two separate hurdles.
- As few as 2 newly covered repositories out of 10 are enough for “supported”. The number of newly covered repositories and groups is always given beside the verdict.
- “Not supported” does not mean a gain below 10 points. One fully covered publisher among 7 gives 14.3 points and is still not supported.
- A percentage gain in this case moves in large steps, so it is a coarse measure and not a precise effect size.
- The statement no longer applies if the number of repositories changes. With fewer than 10 there is no verdict. With more, the 10-point condition can decide.

**H3 verdicts (Experiment 3).** H3 tests whether coverage can stand in for real loading. It is tested once for P4 and once for P6. Both results are always reported, side by side, with no pooled or combined verdict.

*Statistical unit*

- **The unit is the publisher group, not the model.** Models from one publisher often share training code, so they are not independent. Each group supplies exactly one model to each test, which removes clustering within groups. Groups are formed across all qualifying model libraries, and a publisher found in two libraries counts once.
- **Selection.** The model is chosen by the fixed procedure below, not by hand. “Model” here means a repository with all its eligible files, as in the coverage formula.
- **Other models from the same group** may be loaded and described, but never enter D or the Fisher test.
- **P4 and P6 use the same selected models.** Their results are therefore related and are never added together as if they were separate observations.

*How the one model per group is chosen*

1. **List the candidates.** Take every repository in the group that is still in the dataset after the exclusions, from all qualifying model libraries together. Record the exact Hugging Face revision and eligible files of each.
2. **Order them.** For each repository, compute the SHA-256 of the UTF-8 text `20261227|` followed by the repository name in lower case. Sort by the hexadecimal result, smallest first. This acts as a random order that anyone can reproduce in any programming language.
3. **Commit the list.** `pilot/data/h3_sample.csv` holds the groups, candidates, revisions and order. It is committed before any model is loaded.
4. **Test without a policy.** Go down the order. Use the first repository whose eligible files all load and pass the inference check without a policy. A failed attempt is repeated once in the same environment before moving on.
5. **Log every skip.** The only valid reasons are that a file is unavailable, does not load, or fails the inference check without a policy. Coverage, imports and expected results are never reasons to skip.
6. **Lock the selection.** Record the selected repositories and the final number of groups before the first load under a policy. A group with no usable repository is left out and logged. A selected model is never replaced afterwards.

Made-up example, to check an implementation:

| Order | Repository | SHA-256 starts with |
| --- | --- | --- |
| 1 | `example/model-b` | `64723e5be864` |
| 2 | `example/model-c` | `9db7c966976d` |
| 3 | `example/model-a` | `eb10a35a93d9` |

*Definitions, applied to each policy separately*

- **Policy.** Built without the model’s own publisher group, from complete traces.
- **Covered.** Every permission requested by every eligible file is in the policy.
- **Loads.** Every eligible file opens under enforcement and passes the same inference check. Any failure counts as not loading. A model that opens with stand-in objects (section 11) and passes the inference check counts as loading. The number of such models is always reported alongside D.
- **Load categories.** Functional loading is not the same as clean policy compliance, so three categories are reported separately:
  1. *Clean load:* no blocked names or stand-ins, and inference passes.
  2. *Load with stand-ins:* the file opens after stand-in substitution, and inference passes.
  3. *Failed load:* the file does not open, or inference fails.

  Categories 1 and 2 count as loading for H3. Stand-in use stays separately visible in the results.
- **Not tested or failed load.** A selected model is marked ‘not tested’ only when PickleBall’s enforcer was bypassed or never processed the file. If the enforcer processed the file but stopped with an error, the model counts as a failed load. The reason is recorded separately. A valid pickle instruction that the enforcer cannot handle is therefore a failed load, and so is a load-stopping denial (section 7).
- **Models with several files.** The rule is applied to every eligible file in the selected repository:
  1. If at least one eligible file has a genuine failed load, the model is a failed load.
  2. Otherwise, if at least one eligible file was not processed, the model is not tested.
  3. Otherwise, the complete model’s loading outcome is evaluated.
- **Infrastructure failure.** A failure of the external infrastructure or environment, such as a container crash or lack of memory, is not an enforcer failure and has its own status. It is not marked “not tested”, even if the enforcer had not yet processed the file.
  - *Retries (point 19).* There is one initial attempt and at most two retries of the same selected model. A retry is allowed only after an identified external infrastructure or environment cause has been addressed.
  - The two-retry limit is a procedural choice by the authors. It is not a threshold derived from research results.
  - If the failure remains unresolved, the group is excluded from the primary D and from the conservative sensitivity D, for both policies. The actual cause is reported separately.
  - *Records.* The original error, exit code, container status, relevant resource and environment evidence, each retry and the final status are recorded.
- **No replacement.** The selected model is never replaced, whether because of its policy outcome or because of an infrastructure failure.
- **Disagreement.** The model is covered but does not load, or is not covered but loads.
- **D.** Groups whose selected model disagrees ÷ groups tested. This gives D for P4 and D for P6. “Groups tested” means groups tested under both P4 and P6, as set out below.
- **Fisher’s exact test.** One-sided, on a 2 × 2 table of covered or not covered against loads or does not load. Each publisher group appears in it once.

*Groups that were not tested or were excluded*

Report the number of publisher groups fixed before policy testing, the number tested under both P4 and P6, and the reason for every group not tested. Use the same evaluable publisher groups for the primary P4 and P6 comparison. Additionally, calculate a conservative sensitivity result in which every group excluded because the enforcer did not process its selected model is counted as a disagreement. Report this separately from the primary D.

**Order of precedence (point 20).** This order decides which excluded groups enter the conservative sensitivity result:

1. If an unresolved infrastructure failure remains under either P4 or P6, exclude the group from both policies’ primary D calculations and both conservative sensitivity calculations.
2. If there is no unresolved infrastructure failure, but the enforcer did not process the selected model under either policy, count the group as a disagreement for both policies in the conservative sensitivity calculation.

| Quantity | Numerator, separately for P4 and P6 | Denominator |
| --- | --- | --- |
| Fixed number of groups | Not a rate | Groups fixed in selection step 6, before policy testing |
| Primary D | Groups in the denominator whose selected model disagrees | Groups tested under both P4 and P6. The same number for both policies |
| Conservative sensitivity D | The primary disagreements, plus every group without an unresolved infrastructure failure whose selected model the enforcer did not process under P4 or P6 | The primary denominator, plus those same groups. Groups with an unresolved infrastructure failure are not included |
| Unresolved infrastructure failures | Not a rate. Reported with cause, number of retries and final status | In neither D |

- A group that was genuinely not tested is not a disagreement in the primary analysis. It appears only in the counts and in the conservative result.
- The numbers must add up, and each fixed group is counted exactly once:
  - fixed number of groups = primary denominator + groups not processed by the enforcer + groups with an unresolved infrastructure failure
  - conservative denominator = primary denominator + groups not processed by the enforcer
  - A group with both problems counts only as an unresolved infrastructure failure.
- For every group left out of the primary D, the status under P4 and the status under P6 are both reported. A group that is excluded for an infrastructure failure under one policy, but was not processed or failed to load under the other, therefore stays visible.
- P4 and P6 keep separate results in both calculations. The selection of groups and models is not changed after policy outcomes are seen.

| Verdict for a policy | Rule |
| --- | --- |
| Supported | The upper 95% confidence limit for its D is below 10%, **and** its covered models load more often than its uncovered ones (Fisher p < 0.05) |
| Not supported | The lower 95% confidence limit for its D is above 10% |
| Inconclusive | Anything else, including too few groups, or no uncovered models to compare |

**Safeguard on “supported”.** H3 cannot receive a supported verdict if the conservative sensitivity result fails the 10% disagreement requirement. The requirement is met only if the upper one-sided 95% exact binomial confidence limit of the conservative disagreement rate is below 10%. If the primary D meets the conditions for “supported” but the conservative result does not meet this requirement, the final H3 verdict for that policy is inconclusive, not supported.

The verdict table uses the primary groups, and so do the Fisher test and the “not supported” verdict. The conservative sensitivity result is a safeguard against claiming support. It does not replace the primary D.

Both limits are one-sided exact binomial (Clopper-Pearson) limits. The 5% error level applies to each policy separately, without correction for testing two. If a model loads under P4 but not under P6, the P6 verdict is inconclusive until the cause is found, because P6 allows everything P4 allows.

*The 10% tolerance*

**The 10% limit is a practical tolerance selected by the authors before any result of this study was seen.** It is not mathematically derived from H1, from the 10-point rescue threshold or from any other result, and it is not an established standard. It means the authors accept coverage as a stand-in for loading if it is wrong for fewer than 1 in 10 publisher groups. Meeting it does not prove that a measured rescue rate is free of coverage errors.

*Sample size*

The target of 61 publisher groups was rechecked by exact calculation, using both conditions for “supported”. The table gives the chance of support for one policy if its true disagreement rate is 2%.

| Publisher groups | Supported allows at most | 5% of models uncovered | 10% uncovered | 20% uncovered |
| --- | --- | --- | --- | --- |
| 29 | 0 disagreements | 43% | 53% | 56% |
| 46 | 1 disagreement | 69% | 76% | 77% |
| 60 | 1 disagreement | 63% | 66% | 66% |
| 61 | 2 disagreements | 83% | 88% | 88% |
| 76 | 3 disagreements | 90% | 93% | 93% |

With 61 groups, “not supported” needs at least 11 disagreements. If true D is exactly 10%, the chance of wrongly finding support is at most 4.9%.

**Assumptions**

1. Publisher groups are independent, and the tested groups represent the publishers the claim is about.
2. The true disagreement rate is 2%, the same for covered and uncovered models. This is a planning assumption, not an estimate from data. With 61 groups and 10% uncovered, the chance of support falls to 72% at 3% and about 40% at 5%.
3. At least 5% of models are uncovered by the policy being tested. P6 may leave fewer uncovered, which would make its verdict more likely to be inconclusive.
4. The policies are treated as fixed. In practice they share training data across groups, and this calculation does not model that.

**How the target is used**

- 61 is the smallest number that gives at least an 80% chance of support for one policy under these assumptions. The chance that both are supported is lower: at least 75% with 10% uncovered.
- It is a target for adequate evidence in Experiment 3. **It is not a condition for starting Experiment 1**, and H1 does not depend on it.
- At 60 groups only 1 disagreement is allowed, so losing a single group matters. Collecting a few more than 61 is sensible.
- With fewer groups, H3 is still reported under the same rule. Below 29 groups, support is impossible. The current trace file is expected to give about 10 separate groups across the four libraries.
- The number of groups is fixed in selection step 6 and does not change after results are seen. The primary D can rest on fewer groups, because groups that were not tested are left out and reported (see “Groups that were not tested or were excluded”).
- **The chances in the table assume that all 61 groups are tested under both P4 and P6.** If fewer groups are tested, the fixed and actual numbers of tested groups and the reasons for every exclusion are reported. The original chances are then not presented as though the full-sample assumption still held.

The verdicts apply to the mix of libraries tested, and results per library are descriptive. If a policy’s verdict is not “supported”, its Experiment 2 results are reported as permission coverage only, not as models that would load. The rescue rate uses both policies, so it needs both to be supported.

**Transformers settings and Experiment 2.** Only model libraries count towards the data gate and the two static analysis decisions. The Transformers settings case is reported beside them as supporting evidence.

**The existing data does not pass the data gate.** Only Ultralytics is expected to qualify. Experiment 1 can still run, but more data is needed before Experiment 2 can support a decision.

**Why rescues must span two publisher groups.** With 6 groups, one fully rescued publisher moves the result by 16.7 points, which would pass the 10-point threshold alone.

**When “adds little” may be claimed.** The decision needs at least 60 publisher groups in every qualifying model library. This is the minimum publisher-group requirement meant here.

This paragraph applies only after steps 1 to 3 above, so only if the data gate is passed and the rule for “static analysis helps” is not met. If the minimum publisher-group requirement is not met, the result cannot be classified as ‘adds little.’ If rescue is 2 percentage points or less and P4 coverage is at least 95% in every qualifying library, report ‘no benefit observed.’ Otherwise, report the result as inconclusive.

The 60-group threshold is an evidence gate. It does not guarantee that the true rescue rate is below 5% or below 2%. If each group is treated as rescued or not, and groups are independent, the one-sided 95% exact binomial upper limits are:

| Groups with a rescue | Groups tested | Upper limit |
| --- | --- | --- |
| 0 | 6 | About 39% |
| 0 | 60 | About 4.9% |
| 1 | 60 | About 7.7% |
| 0 | 149 | About 2.0% |

One rescued group among 60 can still meet the 2-point rule, although its upper limit is above 5%. Showing a true rate below 2% would need about 149 groups with no rescue at all. A result that meets the rule is therefore reported with its counts and its limit, and never as proof that the true rescue rate is at most 2% or below 5%.

**Evidence needed for a decision.** Apart from the H1 and H3 verdicts, thresholds apply only to Experiment 2 results from complete traces, with imports, builtins and invocations. An import-only version may be reported as preliminary, but cannot trigger a decision.

## 9. Leakage controls

No information about a held-out publisher may reach the policy tested on it.

1. Learned policies are rebuilt for every fold from training groups only.
2. All files of a repository stay in one fold in both splits. In the primary publisher-group split, all linked copies also stay together in one fold.
3. `evaluation/policies/baseline/` is never used to build or tune a policy.
4. P1, P2, P3 and P5 are generated and hashed before any coverage is computed for them.
5. The trimming rule and P1 depend only on PyTorch, not on any traced model.
6. Test-case membership and publisher grouping use metadata, never imports.
7. The evaluation script stops with an error if a held-out repository appears in training. In the primary split, it also stops if a linked copy does. Leave-one-model-out may keep linked copies in training and is labelled as deliberately optimistic wherever it is reported (section 5).
8. New data collected after Experiment 1 follows the same rules. Its sources and search terms are fixed before collection.
9. Library commits, analyzer settings and patches are not adjusted after seeing which models fail.
10. The scripts are tested only on small made-up data with known answers, then committed before the first run on the trace file. The offline checks behind the section 3 and 4 counts are allowed: reading names, tags and file names, and comparing repeated rows of the same repository. Any later fix is recorded in `pilot/amendments.md`, with results before and after it.

**Remaining bias that cannot be removed.** PickleBall’s patches and name mappings were developed on its benchmark, which may favour P2, P3 and P5 on the four original libraries. Results on untuned libraries are therefore reported separately.

## 10. Expected output files

All new files go in a separate `pilot/` folder. PickleBall’s existing source is not modified further.

| File | Content | Experiment |
| --- | --- | --- |
| `pilot/preregistration.md` | The approved version of this document | All |
| `pilot/data/traces.jsonl` | One cleaned record per eligible file | 1 |
| `pilot/data/exclusions.csv` | Every excluded row or file, with its reason | 1 |
| `pilot/data/unreadable_rows.csv` | Written only if a row cannot be read: line, repository and reason. Processing stops | 1 |
| `pilot/collect_hf_metadata.py` | The metadata and hash collection script | 1 |
| `pilot/export_p1.py` | The P1 export script | 1 |
| `pilot/exp1.py` | The script that prepares the data and computes coverage | 1 |
| `pilot/test_exp1.py` | Tests of the scripts on made-up data | 1 |
| `pilot/repro.py`, `pilot/test_repro.py` | Shared tools for hashes, the manifest and the comparison of two runs, which `exp1.py` needs, and their tests | All |
| `pilot/data/hf_snapshot/` | Hugging Face metadata and model cards, with retrieval times | 1 |
| `pilot/data/links.csv` | Every link between repositories, with its rule and evidence | 1 |
| `pilot/data/rule4_candidates.csv` | Statements the script lists for link rule 4, before any decision | 1 |
| `pilot/data/rule4_decisions.csv` | Model-card decisions: each statement judged for link rule 4, both labellers’ independent decisions, and how any disagreement was resolved. Columns: `test_case`, `repository_a`, `repository_b`, `source`, `evidence`, `decision_labeller_1`, `decision_labeller_2`, `final_decision`, `resolution` | 1 |
| `pilot/data/cause_labels.csv` | Missing-permission cause labels: one row per repository–permission pair that P4 misses. Columns: `test_case`, `repository`, `permission`, `cause_labeller_1`, `cause_labeller_2`, `agreed_cause` | 1 |
| `pilot/data/groups.csv` | Repository, publisher, group and reason for any merge | 1 |
| `pilot/policies/p1_core.json` | The exported PyTorch allowlist | 1 |
| `pilot/policies/p1_core.provenance.json` | How P1 was exported: package, SHA-256, Python and operating system | 1 |
| `pilot/results/exp1/coverage_by_fold.csv` | Test case, split, fold, policy, repositories tested and covered, for the main analysis and the sensitivity checks | 1 |
| `pilot/results/exp1/missing_permissions.csv` | Under publisher hold-out, each repository–permission pair that P1 or P4 misses, the files affected, and the cause for P4 misses | 1 |
| `pilot/results/exp1/possible_missing_traces.csv` | Possible missing traces, reported separately from coverage | 1 |
| `pilot/results/exp1/link_scenarios.csv` | Hypothetical-link scenarios S0 to S15 (section 5), kept apart from the primary result | 1 |
| `pilot/results/exp1/summary.md` | Results, counts, unresolved rule 4 pairs, the hypothetical-link scenarios (section 5), limitations and deviations | 1 |
| `pilot/policies/` P2, P3 and P5 files | Static policies, with generation logs. For each policy: repository commit, manifest, cache hashes, original output paths and commands, and the check that nothing was overwritten. Each is copied here only after verification | 2 |
| `pilot/results/exp2/` | Coverage, rescue rate, permission counts and analysis cost. The Experiment 2 decision, or the statement that the data gate is not passed, with the “too narrow” finding beside it | 2 |
| `pilot/data/h3_sample.csv` | Publisher groups, candidates, revisions and selection order for H3, committed before any loading | 3 |
| `pilot/results/exp3/` | Loading outcomes with the three load categories and the stand-in records. For H3: fixed number of groups, groups tested under both P4 and P6, groups not processed by the enforcer, unresolved infrastructure failures, the status under P4 and under P6 for every group left out of the primary D, primary D and conservative D. For every infrastructure failure: original error, exit code, container status, relevant resource and environment evidence, cause, each retry (at most two) and final status. Security outcomes with the seven observations, the operation that triggered a stand-in, the resulting enforcer behavior, and the five categories. Load times | 3 |
| `pilot/manifest.json` | SHA-256 of every input, policy and output | All |
| `pilot/amendments.md` | Dated changes made after approval, with reasons | All |

## 11. Reproducibility and limitations

Another person should be able to regenerate every Experiment 1 table from a clean checkout with one command.

**Reproducibility requirements**

- Record the repository commit, Python version, package versions, operating system and processor.
- PyTorch 2.6.0 defines P1 and the P3 trimming rule only. Pin every library commit for static analysis, and use the matching library version for real loading.
- Use three kinds of environment, and never mix them:

| Environment | PyTorch | Used for |
| --- | --- | --- |
| Allowlist | 2.6.0 | P1 export and P3 trimming |
| Policy generation | Not needed | Static analysis for P2, P3 and P5 |
| Model loading, pinned separately for each library | 2.5.0 by default | Experiment 3 |

- The default of 2.5.0 for Flair, PyAnnote, YOLOv5 and Ultralytics matches the version that PickleBall’s enforcer images install. The original does not fix the versions of these four libraries, so this is close to the original setup but not an exact copy of it.
- Keep these environments apart from the original setup. They use new files under `pilot/envs/`, their own image names, a separate copy of the repository and separate results folders. No original Dockerfile, `docker-compose.yml` or script is changed.
- Fix the version of every package in each environment. The build stops if the installed PyTorch version is not the planned one.
- For every loading run, record the exact container image digest, dependency lockfile and environment configuration, in addition to the PyTorch and library versions.
- Record the exact Hugging Face revision of every newly traced model.
- Run Experiment 1 twice from clean checkouts and confirm that output hashes match.
- Validate any new tracer on hand-made harmless pickles with known contents before using it.
- Log every analyzer retry and failure. A policy that fails after 5 attempts is reported as missing, not dropped.
- After an infrastructure failure in Experiment 3, retry the same selected model at most twice after the initial attempt, and only once the identified external cause has been addressed (section 8). This limit is separate from the 5 analyzer attempts, which apply to policy generation.
- Run Experiment 3 only in isolated containers, with no network and no host write access.

**Loading rules for Experiment 3.** From version 2.6.0, `torch.load` uses PyTorch’s own `weights_only` loader by default. PickleBall’s enforcer works by replacing Python’s `pickle` module, so that default can skip the enforcer without an error. In 2.5.0 the default is still the `pickle` module, but a library can choose either loader in both versions.

1. **Compatibility check first.** Every selected model must load and pass the inference check without a PickleBall policy, in its library’s environment, before any policy is tested on it. This is step 4 of the H3 selection (section 8). A model that fails is logged and is not counted for or against any policy.
2. **The check runs in isolation.** Loading without a policy can run code hidden in a file. The check uses an isolated container with no network access and no host write access.
3. **Exceptions apply to a whole library.** An exception to PyTorch 2.5.0 is never made for individual models.
4. **When an exception is permitted.** Only if the fixed library version declares 2.5.0 unsupported, or the library cannot pass the compatibility check with it. A policy result is never a reason. The library fails the compatibility check only if there is evidence that the PyTorch version is the cause, such as a reproducible import error, dependency conflict, or missing/incompatible PyTorch function. One damaged or unusual model is not enough.
5. **Which version is chosen.** The supported version closest to 2.5.0.
6. **Record it first.** If the loading version changes, an amendment to this preregistration is recorded in `pilot/amendments.md` before any policy is tested on that library. It gives the reason, the evidence and the actual version used. The compatibility checks are then repeated for all selected models of that library with the new version.
7. **Same setup for every policy.** Within each library, P1 to P6 use the same PyTorch version, library version and enforcer.
8. **Native loading is separate.** Results from PyTorch’s own `weights_only=True` loader are reported in their own row, with the PyTorch version, and are never called P1. That loader uses the allowlist built into the installed version, which under 2.5.0 is not the same list as P1.
9. **Verify the loader for every load.** The actual loader handling each model load must be verified. A load counts toward P1–P6 only when PickleBall’s enforcer demonstrably handled that load. Two cases are kept apart (section 8):
   - The enforcer demonstrably processed a load and stopped with an error attributable to the enforcer: a failed load.
   - An unrelated infrastructure or environment failure: recorded separately, and not an enforcer failure.

   The present marker-file check may show only that the enforcer started at some point. It does not prove that the enforcer handled the complete model file. A stronger check has been written and tested on made-up files only. It has not been verified with the real enforcer and is still open.

   Setting `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1` is not, by itself, evidence that the enforcer handled it. That setting may be needed from version 2.6.0, but it does not override code that explicitly requests `weights_only=True`.

**Stand-in objects.** The enforcer does not always stop when a file asks for a blocked name. It can put a stand-in object there and continue, so a file can open although something was blocked. The following are therefore recorded separately for every load under a policy:

- Whether the file opened without an error (ordinary load success).
- The number and identity of the blocked names.
- The number of stand-in objects created.
- Whether loading stopped because a stand-in was invoked, stopped for another reason, or continued.
- For each invocation of a stand-in (section 7): the operation that triggered it and the resulting enforcer behavior.
- Whether the inference check succeeded.
- Whether PickleBall’s enforcer actually handled the load, and the evidence for it.

A file that opens after a blocked name was replaced is reported as “loaded with stand-ins”, apart from clean loads (section 8). It does not automatically count as an unqualified successful policy load. In H3, held-out compatibility and the false blocking rate, it counts as loading if it passes the inference check, and the number of such models is always reported beside the result. H3 marks a publisher group as “not tested” only if the enforcer was bypassed or never processed the file, and keeps infrastructure failures separate (section 8). The loader and the enforcer are not changed for this study.

**Known vulnerabilities in weights-only loading.** Two published advisories describe flaws that a malicious file can use even with `weights_only=True`:

- CVE-2025-32434 allows remote code execution. It affects PyTorch 2.5.1 and earlier, and is fixed in 2.6.0.
- CVE-2026-24747 allows memory corruption that may lead to arbitrary code execution. It affects 2.9.1 and earlier, and is fixed in 2.10.0.

**Version used to load models.** PyTorch 2.5.0, the default for Experiment 3, is in the affected range of both. **Version used to construct P1.** PyTorch 2.6.0 is in the affected range of the second. It is used only to export a list of names and loads no model. These versions are used to match the original setup and to fix P1, not because they are secure.

This study does not describe PyTorch’s weights-only loading, PickleBall, P1 or any other policy as “safe”. A security result states only which tests were blocked. This study has not established whether either vulnerability affects files loaded through PickleBall’s enforcer.

**Limitations**

1. Experiment 1 measures import coverage only. It is not evidence of compatibility or security.
2. The trace file lacks builtins, invocations, dates and model revisions.
3. Popular repositories were sampled, so results may not hold for rare models.
4. PyAnnote and YOLOv5 cannot be tested by publisher hold-out with the current data, and Flair has only three groups.
5. The Transformers settings case is not a model, so it cannot stand in for model libraries.
6. Coverage is strict. It can understate real loading, because unused imports do not block a model.
7. Learned policies assume benign training models.
8. Security tests cover known cases only and cannot prove a policy safe.
9. Files whose tracing failed are completely missing from the trace file, and only one of several same-named files is kept. Coverage therefore refers to recorded files only, and the size and direction of the error are unknown (section 3).
10. The current data has too few publisher groups to support H3, whatever the result.
11. Hugging Face hashes and cards describe the current repositories, which may differ from the traced versions. Some copies may stay undetected.
12. With exactly 10 repositories, the 10-point condition of H1 never decides the Ultralytics verdict. Only the condition of 2 publisher groups does (section 8).
13. P1 to P6 permit functions and classes by name. They cannot detect that an allowed module has been replaced by a malicious module with the same name. *What was reported:* the ShadowPickle paper (Pradhan et al., arXiv 2026) reports attacks of this kind against `weights_only`. It did not test PickleBall. *What we infer:* P1 to P6 share this weakness, because they also check names only. This study does not test that inference.

**Changes after approval** go in `pilot/amendments.md`, with date, reason and whether results had been seen. Experiment 1 results are not used to revise the thresholds or methodology of Experiment 2 or 3. Any analysis not listed here is labelled exploratory.

**When points 18 to 22 are resolved.** Points 18 to 21 must be resolved by a dated amendment before any author examines Experiment 1 coverage results. Point 22 may be resolved after Experiment 1 results are available, but only through controlled tests of the enforcer that do not use or depend on Experiment 1 results. It must be resolved before Experiment 3 begins. None of these amendments may change the approved hypotheses, thresholds, grouping rules or analysis methods. Any proposed change to those items requires a separate amendment and author approval before the affected experiment starts. Such a separate amendment may not rest on Experiment 1 results either.

## 12. Approval checklist

Formal approval of the methodology and permission to start work are two separate things.

**Methodology: one approval for all three experiments.** On 27 December 2026 the methodology of Experiments 1, 2 and 3 was approved in principle together, before any Experiment 1 result existed. This covers the research question, hypotheses, policies, dataset rules, grouping, metrics, thresholds and analysis methodology. Every author in the first table under “Approval fields” formally approved it on 29 December 2026. Points 18 to 21 are also resolved in principle. For point 22 only the test-first approach is, and the final classification waits for the controlled tests. Section 11 sets when each must be settled.

**Starting work: a separate gate for each experiment.** Neither the approval in principle nor the formal approval authorizes any of the following. Each needs its own explicit go-ahead:

- starting Experiment 1, 2 or 3
- metadata collection
- the final P1 export
- running anything on project data, or loading any model
- building any environment
- a Git commit or push

The checklist has three groups, one for each experiment. An experiment may start only once every item in its own group is ticked and its start has been explicitly approved. An item that states a rule is ticked when the rule is formally approved, not when the work under it is finished. For example, causes are labelled after the run of Experiment 1.

Unfinished Experiment 2 or Experiment 3 implementation does not, by itself, prevent Experiment 1 from starting once its own prerequisites and separate approval are satisfied. The rules in groups B and C are formally approved together with group A, before Experiment 1 results are examined.

No work is authorized by this list.

### A. Experiment 1 prerequisites

*Question and hypothesis*

- [x] Research question, contribution and H1
- [x] H1 rule: at least 10 points, and at least 2 publisher groups

*Dataset*

- [x] Test cases, including Transformers settings as a separate case
- [x] File-reading, inclusion, exclusion and duplicate rules
- [x] Case-sensitive matching of training-state file names (section 3)
- [x] Possible missing traces reported separately, without changing coverage

*Publisher grouping and hold-out*

- [x] Publisher-merging rules, publisher hold-out and leakage controls
- [x] Link rule 4 decided independently by two labellers, with disagreements recorded
- [x] Sensitivity check that treats unresolved pairs as linked, without changing the verdict
- [x] Hypothetical-link scenarios for Ultralytics, as a secondary sensitivity analysis that never changes the primary result

*Policies*

- [x] P1 taken from PyTorch 2.6.0 instead of PickleBall’s 59-entry file
- [x] P4 construction
- [ ] Final P1 export made, after its own go-ahead

*Metrics and thresholds*

- [x] Experiment 1 metrics, with equal weight per publisher group
- [x] Experiment 1 thresholds: 10 and 2 points, the minimum of 5 publisher groups and 10 repositories, and intervals only from 20 groups
- [x] Causes labelled and counted once per repository–permission pair

*Metadata and scripts*

- [ ] Metadata collection approved, if metadata is needed for the agreed Experiment 1 analysis. In the present design it is needed, because the link rules use file hashes and model cards
- [ ] Metadata script, run on an author’s computer without downloading weights
- [ ] Scripts ready, and all tests on made-up data passed

*Approval*

- [x] Methodology of all three experiments formally approved by all authors, with names and date
- [ ] This document and the prepared data committed to the repository, after their own go-ahead
- [ ] Explicit go-ahead to start Experiment 1

*Before any author examines Experiment 1 coverage results. This is not a condition for starting Experiment 1*

- [ ] Points 18 to 21 resolved by a dated amendment (section 11)

### B. Experiment 2 prerequisites

*Rules*

- [x] H2
- [x] P2 to P6 construction
- [x] C1 as an exploratory control
- [x] Experiment 2 metrics, with equal weight per publisher group
- [x] Experiment 2 thresholds of 10 and 2 points, including the data gate, the 60-group condition, the decision order, and settings files not counting towards model decisions

*Generation and checks*

- [ ] Static analysis and generation of P2, P3, P5 and P6, with commands, manifests, cache contents and output paths checked
- [ ] Limit of 5 analyzer attempts implemented
- [ ] Point 18: P2, P3 and P5 generated in a dedicated separate repository copy, with separate manifests and output directories, original cache inputs preserved, and the check that nothing was overwritten
- [ ] Manifest entry for the Transformers settings case, added by amendment (section 6)

*Data and approval*

- [ ] Enough data for the data gate, with complete traces (section 8)
- [x] Methodology of all three experiments formally approved by all authors, with names and date
- [ ] Explicit go-ahead to start Experiment 2

### C. Experiment 3 prerequisites

*Rules*

- [x] H3 rule: separate verdicts for P4 and P6, one model per publisher group chosen by the fixed procedure, and an author-selected 10% tolerance
- [x] 61 publisher groups as an evidence target for Experiment 3, not a condition for Experiment 1
- [x] PyTorch 2.5.0 as the default loading version for the four pilot libraries
- [x] Security outcome categories and the seven observations
- [x] Point 19: one initial attempt and at most two retries after an infrastructure failure, with the records in section 8
- [x] Point 20: order of precedence between infrastructure failures and models the enforcer did not process (section 8)
- [x] Point 21: a load that continues after a stand-in was created and then stops for another reason is inconclusive (section 7)

*Implementation and checks*

- [ ] Loading environments, Docker isolation and compatibility checks
- [ ] Verification that the enforcer handled each load
- [ ] Point 22: stand-in definition checked against the enforcer and with small controlled tests, and the final classification set by a dated amendment based only on them
- [ ] H3 calculations, including the conservative sensitivity result, tested on made-up data
- [ ] Output records for every loading and security test
- [ ] Repository, file path and SHA-256 of the disputed file recorded (section 7)

*Approval*

- [x] Methodology of all three experiments formally approved by all authors, with names and date
- [ ] Explicit go-ahead to start Experiment 3

### Approval fields

Names are filled in only when the people have confirmed their roles.

**1. Formal approval of the methodology of Experiments 1, 2 and 3.** Each author signs separately. Signing does not authorize any work.

| Role | Name | Signature | Date |
| --- | --- | --- | --- |
| Author 1 | Sara Bafna | Sara Bafna | 29 December 2026 |

**2. Authorization to start work.** Each row is a separate decision. None can be authorized before all authors have signed table 1.

| Work | Needed for | Authorized by | Date |
| --- | --- | --- | --- |
| Commit or push of this document and the scripts | Experiment 1 | | |
| Metadata collection | Experiment 1 | | |
| Final P1 export | Experiment 1 | | |
| Commit or push of the prepared data | Experiment 1 | | |
| Start of Experiment 1 | Experiment 1 | | |
| Environment builds and policy generation | Experiment 2 | | |
| Start of Experiment 2 | Experiment 2 | | |
| Environment builds and controlled enforcer tests | Experiment 3 | | |
| Start of Experiment 3, including model loading | Experiment 3 | | |

**3. Labellers**

| Role | Name |
| --- | --- |
| First labeller | [TO BE CONFIRMED] |
| Second independent labeller | [TO BE CONFIRMED] |
