# Amendments to the preregistration

## Amendment 1

**Controlling document:** `Final preregistration approval candidate - round 8.md`, SHA-256 `3836fa86af7c8a5a214edeac3e99a9542981f55317dc1986d32190131c6238a3`. Its sections 1 to 12 become `pilot/preregistration.md`.
**Date:** 29 December 2026
**Recorded by:** Sara Bafna
**Results seen:** no Experiment 1 coverage result had been examined by any author.
**Reason:** the timing rule in section 11 requires points 18 to 21 to be recorded before Experiment 1 coverage results are examined.
**Not changed:** hypotheses, thresholds, grouping rules and analysis methods.

**A. Points 18 to 21** are resolved as written in the approved preregistration: point 18 in section 6, points 19 and 20 in section 8, and point 21 in section 7.

**B. Retry limit (point 19).**

1. Each policy has one initial attempt and at most two retries for the same selected model. The count is for the whole model under that policy, not for each file.
2. A retry is allowed only after an identified external cause has been addressed.
3. The same limit applies to the compatibility check without a policy (section 8, selection step 4). An ordinary failure there, without an infrastructure cause, is still repeated once, as step 4 says. No candidate gets more than three attempts in total.
4. If an infrastructure failure in that check remains after the last retry, the candidate counts as “does not load” without a policy (selection step 5). It is logged with its actual cause, and the next candidate in the fixed order is used. This can happen only before the selection is locked in step 6.

**C. Crash without an identified cause.**

1. If the enforcer was processing the file and an error was raised, the cause is identified and the model is a failed load. This includes a denied name, an invoked stand-in, an instruction the enforcer does not support, and any Python error raised during loading. The only exception is an error that the records trace to an external cause, such as lack of memory. That is an infrastructure failure.
2. If the process ended without such an error, and the records show no external cause, the crash is recorded as “unresolved, cause not identified”. It is not classified as an enforcer failure and is not retried.
3. For eligibility it is treated like an unresolved infrastructure failure under point 20. The group is left out of the primary D and the conservative sensitivity D, for both policies.
4. Such groups are counted and listed separately from failures with a known external cause.

**D. Several files with different outcomes.** The outcome of every file is recorded. If any file has an unresolved infrastructure failure, point 20 decides whether the group is eligible, even if another file has a genuine failed load.

**E. Visibility.** For groups left out under C or D, or under step 1 of point 20, the report states how many had a failed load, an unprocessed file or a crash without an identified cause under P4 or P6. It also shows what the conservative D and its upper limit would be if those groups counted as disagreements. This figure is descriptive and changes no verdict.

**F. No silent replacement.** After selection step 6 a selected model is never replaced. Before that step, every skipped candidate is logged with its reason.

## Script Correction 1 — G4 Metadata Collector

- **Date:** 2026-12-29
- **Recorded by:** Sara Bafna
- **Results seen before this change:** No real metadata collection results or Experiment 1 coverage results had been examined.
- **Reason for change:** Offline testing identified issues involving incomplete model-card responses, repository redirects losing the file-list query, and request pacing.
- **Changes made:**
  1. Increased the request interval to 3.5 seconds.
  2. Preserved the `blobs=true` query when following repository redirects.
  3. Added detection of truncated responses.
  4. Added an automated test for the correction.
- **Validation:** 109 synthetic tests passed before the correction; 110 synthetic tests passed after it.
- **Scope:** This correction changes metadata collection reliability only. Research hypotheses, thresholds, repository selection, grouping rules, and analysis methods remain unchanged.
- **Real-data status:** No Hugging Face metadata collection has been performed as part of this correction.

## Deviation Note 1 — Labelling for link rule 4

- **Date:** 2026-12-29
- **Approved by:** Sara Bafna, by project message at 14:54 UTC (20:24 IST)
- **Results seen before this note:** no Experiment 1 coverage was computed or examined, and no labels were compared.
- **Not changed:** the wording of link rule 4, the 40 listed statements, hypotheses, thresholds, grouping rules, metrics and analysis methods.

**A. Reason.** Sara Bafna, sole author, had been named as one of the two labellers. Sara reports two exposures to ChatGPT: first, explanations and recommendations for the first five statements (R4-001 to R4-005), received before making initial decisions; later, provisional yes/no answers and explanations for all 40 statements. Sara also knew the provisional publisher groups and how links could affect the H1 verdict. Sara can therefore not give an independent decision on any of the 40 statements.

**B. Labellers.** Sara Bafna does not label. Any decisions Sara already made are not used. Two people who are not authors decide every statement separately and without AI, as Round 8 describes. Labeller 1 takes Sara's place and is chosen as someone who has seen no AI answers about the statements, publisher groups, import lists or coverage. Labeller 2 was named before this note. That person's relationship to the author is withheld here, because they have not consented to its publication.

**C. A separate AI assessment.** At Sara's request, the AI model Claude also assessed all 40 statements on 29 December 2026. The file is kept as a record (SHA-256 `7b9e9ec7573f24ac8305296da605e908b058886211bbd5f0b03a11a2d67e7c34`) and is used in no decision. Whether Sara opened it: not stated at the time of approval. Sara's answer is added here, with its date, when it is given. Other changes to the approved text are the date and approval fields and the privacy change described in Amendment 2, section J.

**D. What labeller 2 had seen.** Sara reports that labeller 2 received an earlier labelling package, and reviewed and approved the G5 preparation work. What exactly labeller 2 read is not known at the time of this note, and nothing is inferred. Each labeller states in a declaration which project files they had read, and whether they had seen or used AI answers, the other's decisions, publisher groups, imports or coverage. The declarations are complete before any labels are compared. What they say is reported in the final G5 report and in the paper.

**E. If a labeller is not independent.** A labeller who had seen AI answers about the statements or the other's decisions, or who used AI, is not counted as independent. The comparison then stops, and a further dated note settles how to continue. Round 8 does not say what follows from having seen publisher groups. That is disclosed.

**F. Working steps that Round 8 does not contain.** None changes the rule. The sheets and instructions, including short explanations of "mirrors", "converts" and "fine-tunes", were prepared with AI help. Labellers can add missed statements, which both then decide. They give the deciding words and a short reason. Files are recorded with their SHA-256 when they arrive, and nothing is compared before both labellers have sent everything.

**G. Reporting.** First agreements and disagreements, final decisions and unresolved cases are reported as registered. The paper states sections A to F in short, and any relationship between a labeller and the author if that person consents.

## Amendment 2 — AI ratings for link rule 4

- **Date:** 2026-12-29, 15:15 UTC
- **Approved by:** Sara Bafna, by choosing "Approve all four steps" on a project decision card
- **Results seen before this amendment:** no Experiment 1 coverage was computed or examined.
- **What Sara Bafna knew at approval:** the provisional publisher groups from link rules 1 to 3, how further links could affect the H1 verdict, and ChatGPT's answers for all 40 statements (Deviation Note 1). The exact final files, including the AI ratings, links and groups, were available to Sara before approval.

**A. Change.** Section 4 requires two people to decide each rule 4 statement, the second independently. No second labeller could be arranged. Two AI passes rate the statements instead. **The registered requirement of two independent human decisions is not met.** This replaces sections B, D and E of Deviation Note 1 and the labelling steps in its section F, for the primary analysis. The rest of the note stands. The wording of rule 4, all other link rules, the grouping method, hypotheses, thresholds, metrics and calculations are unchanged.

**B. The passes.** The two passes are separate, not independent in the sense of section 4. Neither saw the other's ratings. In the second round each could see which statements had been added, but not by whom. They had the same task and come from the same company. Pass 1 is the model `claude-opus-5-6` and pass 2 is `claude-sonnet-5-6`, both from Anthropic, run on 29 December 2026. Each got the two registered paragraphs on rule 4, the 40 statements and the full cards, and gave an answer, exact words, a reason, a confidence and whether the wording of the rule is unclear. They could name missed statements, and both then rated the merged list of 25. The task named no groups, hypotheses, imports or earlier answers. The program that started them also passed on four general project messages from Sara and a one-line status note. These say that human labelling was being replaced and that the study wanted to finish soon, but contain no group result, answer or criterion for rule 4. Records of all tool calls show that both opened only their own input folder.

**C. Combining rule,** fixed in writing before the passes ran, by the AI session that prepared G5. That session knew the provisional groups and its own earlier assessment.

| Ratings | Final decision |
| --- | --- |
| Both yes, or both no, and neither marks the wording as unclear | That answer |
| The passes differ, or either marks the wording as unclear | `unresolved` |
| A `base_model` row without a final yes on a card or name row for the same pair | Never yes. `unresolved` if both said yes |

As registered, an `unresolved` pair is not linked in the primary analysis and is linked in the sensitivity analysis. The passes did not discuss, and no answer was changed or repeated because of its content.

**D. Fixed ratings.** `pilot/data/rule4_decisions.csv` has the SHA-256 `44b2a1784e47dd0b7d65854c0e84a1a2e8f0f48a8783ba945f2717808ed763f2`. Its columns are `rating_ai_1` and `rating_ai_2` instead of `decision_labeller_1` and `decision_labeller_2`, so that no AI answer is recorded as a person's decision. The task, the exact prompts, both passes' full outputs, the combining rule and the table of all ratings are in `pilot/data/rule4_ai_ratings/`.

**E. Script Correction 2.** `exp1.py` accepts these column names, allows `unresolved` when both passes gave the same answer but the wording was unclear, and says in the summary that AI rated the statements. No calculation is changed. A test shows that all result files other than the summary are identical with both column names. Two tests are added, and all 112 pass. SHA-256: `exp1.py` `bf443edae487870f91479f4fcc7a01b9845b08e1cf271379c81aa22913821e4f`, `test_exp1.py` `a2ae97c6c7964ac2fcb604120a7049ce5569a3d9f23a1de82ba3f6dd3fc15a21`.

**F. What this means for the results.** H1 outcomes of the model cases, which use rule 4, are reported as **exploratory**, not as the registered confirmatory test. They are shown together with the registered sensitivity analysis that links every unresolved pair, and for Ultralytics with the 15 registered link scenarios. The Transformers settings case does not use rule 4, so this change does not affect its H1 test.

**G. Limitations.**

1. The two passes are models from the same company. Their agreement can reflect shared errors and is not evidence of independent human judgement.
2. AI also prepared the statement list, the task and the combining rule. The model cards are public, so the models may have seen them in training.
3. The same request may give other answers another time. The study therefore fixes the stored outputs, not the ability to obtain them again.
4. Unresolved pairs are handled cautiously. If many remain, the sensitivity analysis can have too few groups for an H1 verdict, and the exploratory result then rests on the primary grouping alone.
5. A copy that both passes miss stays unlinked, which can make learned coverage look better than it is. The link scenarios show part of this risk.

**H. Later human check.** If a person who is not an author, and has not seen the AI answers, later decides the statements without AI, their answers are compared with these ratings. Agreements and differences are reported. If the links would differ, the analysis is repeated with the human decisions and shown beside this one. The primary result is not replaced silently.

**I. Earlier AI assessments.** ChatGPT's answers were not available to the passes or used. Claude's earlier assessment of the 40 statements was made with knowledge of the provisional groups. It decided nothing. Where it differs from these ratings is kept in the project record.

**J. Privacy change to Deviation Note 1.** Before the note was committed, its sections B and G were changed so that they do not state labeller 2's relationship to the author. A sentence in section C now refers here. That person has not consented to publishing it. The withheld detail does not affect the ratings, because labeller 2 decided nothing. The text as first approved is kept in the private project record. SHA-256 of `amendments.md` with that text: `74e2da891ae9520dfe8653fcb1655df6bb5eb82b4910bf95395130fd4ea0dc05`.

**K. Disclosure in the paper.** The paper says in its methods, results and limitations that AI rated rule 4 in place of the two registered human labellers.

## Amendment 3 — Definitions of the causes for missing permissions

- **Date adopted:** 2026-12-29, 15:16 UTC
- **Entered here:** 2026-12-29, 15:20 UTC
- **Approved by:** Sara Bafna, by choosing "Adopt the definitions" on a project decision card
- **Results seen before this amendment:** none. It was adopted before Experiment 1 ran. When it was entered, both runs had finished and been compared by hash, but no result had been opened.
- **Reason:** section 7 names six causes without defining them. The share of one cause matters for the "too narrow" finding in section 8.
- **Not changed:** the six causes, the 80% limit, the agreement figures, and the requirement that two people label the causes.
- **Drafted by** an AI model (Claude). SHA-256 of the definitions below, from "The question" to the last list item: `0a0001359e287a062b1ba4dea6af3b85e5aea390784c9631557fb11c5e2fe279`

**The question for each missing permission:** why was this name not learned from the other publisher groups, and not in the shared core? Give one cause. Go down the table and **take the first row that fits**.

| Order | Cause | It fits when |
| --- | --- | --- |
| 1 | metadata added after creation | The name is needed only for information stored beside the model, such as training settings, logs or dates, and not for its weights or structure |
| 2 | version change | The same object is available under another name because a library moved or renamed it between versions, and release notes or source code show this |
| 3 | name mismatch | The same object is available under another spelling or import path, without evidence of a version change. Example: `__builtin__` and `builtins` |
| 4 | PyTorch class | The name belongs to PyTorch itself (`torch`) |
| 5 | library class | The name belongs to the library that defines the test case, such as Flair in the Flair case |
| 6 | third-party class | Everything else: other packages, the Python standard library, and the model author's own code |

"Available" means: in the shared core, or learned from the training groups of that split.

- "Class" includes functions and other importable names.
- For "metadata added after creation", the trace shows no time. The labeller judges the purpose of the name and notes the evidence.
- Every label gets one line of evidence, such as a link to the source code.
- If nothing is certain, take the best supported row and write "uncertain" in the evidence.

## Clarification 1 — Unresolved statements, and the timing of Amendment 3

- **Date:** 2026-12-29
- **Approved by:** Sara Bafna, in the project chat
- **Results seen before this entry:** yes. Both Experiment 1 runs were finished and their results had been opened.
- **Not changed:** every rating, final decision, link, group, rule, definition, calculation and result. The text of Amendments 2 and 3 stays as it is.

**A. "Unresolved" is wider here than in Round 8.** In section 4, a statement is `unresolved` only if two people still disagree after discussing it. Under the combining rule of Amendment 2, a statement is also `unresolved` when either AI pass marks the wording of the rule as unclear, even if both gave the same answer. Of 65 statements, 28 are `unresolved`:

| Reason | Statements |
| --- | --- |
| The passes gave different answers | 3 |
| Both answered no, at least one marked the wording as unclear | 24 |
| Both answered yes, at least one marked the wording as unclear | 1 |

**B. What this affects.** The primary links are the same as if the unclear marks had been ignored: a no makes no link, and the pair with the double yes is already linked by a file hash. The sensitivity analysis "unresolved pairs linked" is affected. It links 10 pairs. For 7 of them, both passes answered no to every unresolved statement. For 2, the passes differed on one statement. The last is the pair already linked by hash. This analysis therefore joins more repositories than disagreement alone would. Its different outcome for Ultralytics is reported with this explanation.

**C. Reading the summary.** "They differed on 3" in `pilot/results/exp1/summary.md` counts different answers only, not all unresolved statements. The file stays exactly as the runs wrote it.

**D. Timing of Amendment 3.** It was adopted at 15:16:41 UTC on 29 December 2026. The runs wrote their results at 15:19:38 and 15:19:40. The entry was made at 15:20:36, before the results were first opened at 15:20:40. These times come from local records on the author's computer. The entry was first committed later, after the results had been opened, so the public history alone does not show this order. SHA-256 of `amendments.md` when Amendment 3 was entered: `29a303a28802e7e725f0c7fbf8858e3a4e3e7cbddb976b5c1d0f30044283cefb`.

**E. Who drafted the definitions.** The AI session that drafted Amendment 3 had also prepared the repository links and knew the publisher groups.

## Amendment 4 — Collection rules and open rules for Experiment 2

**Date:** this text was completed on 30 December 2026 (UTC). It applies from its approval. The commit that adds it to this file states the UTC date and time of the approval in its message.
**Approved by:** Sara Bafna, sole author, in the project chat
**Results seen:** the Experiment 1 results were opened on 29 December 2026 at 15:20 UTC. Sara Bafna, sole author, and the AI model that wrote this text knew them before this amendment was approved, including P4 coverage of 50.0% for Ultralytics and 26.2% for Flair. Most of parts A to C was drafted before the results existed, as part of a wider draft that was not approved. The exact search queries, the additions to A.2 and A.4 on complete reads, repeated answers and matching repositories, point B.4, the last two sentences of C.2, and parts D to G were written afterwards. On 29 December 2026, before this amendment was approved, the static policies P2, P3 and P5 for the four registered libraries, and the P5 variant for the 59-entry check, were generated as candidates from public source code, at the commit named in E.4. They were generated three times, on two machines, and all 16 files were identical each time. When this amendment was approved, no person or AI had been shown a permission in the policies of the four libraries, the number of permissions in them, or a line of their analyzer logs, as far as the project's records show. Scripts had read these files to check their format, compute hashes, compare the generations with each other, and search for error words, network settings, email addresses, passwords and keys. These searches displayed the number of matching lines in each log and one type of Java error. The files were stored without encryption, so this statement rests on records and not on a technical barrier. No Experiment 2 coverage or rescue had been computed. Before approval, the author and the AI model that wrote this text knew the results of a test of the analyzer on 12 small made-up packages. No model was used. Two of the 12 gave unexpected answers: classes reached through some common forms of import were missing, and neural network classes unrelated to the model class were allowed. Six of seven harder forms, named beforehand as possible misses, were also missed. Missing names can lower the measured rescue, and extra names can raise it. No rule was changed because of these tests, and the analyzer is not changed. A low rescue would describe PickleBall's analyzer, not static analysis in general. The choice of commit could not change the policies: compared with the registered fork, the files that the generation uses differ in one line of `pickleball-generate.py`, which this generation route does not run. No Experiment 2 data had been collected. A wider version that adds further libraries was also prepared, and a third option was described that would add libraries only if fewer than three of the registered ones qualified. Sara Bafna chose this version on 29 December 2026 at 18:07 UTC, after the Experiment 1 results were known and before any Experiment 2 repository or publisher count was seen.
**Status:** these rules are not preregistered. They were fixed after the Experiment 1 results and before Experiment 2 data were collected. Every report of Experiment 2 says so. The hypotheses, thresholds, order of the decision and the four model libraries are preregistered.
**Reason:** section 9, rule 8 requires sources and search terms to be fixed before collection. Section 6 requires a manifest entry for the settings case. The remaining rules close points that the preregistration leaves open and that Experiment 2 cannot run without. None rests on Experiment 1 coverage. Where a rule was written with an Experiment 1 finding known, it says so (D.2 and part F).
**Applies to:** the Experiment 2 dataset and analysis, and the H3 sample drawn from that dataset. Experiment 1 is not affected.
**Not changed:** the four model libraries, hypotheses, metrics, all numerical thresholds, the order of the Experiment 2 decision, the publisher hold-out and all link rules, including the generic file names.
**Added:** how repositories are found and limited (part A), files that cannot be traced and technical failures (part B), a missing static policy (part C), link statements that AI rated in Experiment 1 (part D), open readings (part E), the settings case (part F) and the machines, revisions and file limits (part G).

**A. Which repositories are collected.**

1. The libraries are Ultralytics, Flair, PyAnnote and YOLOv5. Membership and eligible files are as in section 3. All four are collected and reported, whatever their size or result. No other library is added.
2. The source is the public Hugging Face model listing, read without an account on one recorded date for all four libraries. Each query below is read once, with all its pages. The answers for a library are joined, and a repository found twice, also for two libraries, is described by the first answer received and counts once per library. A repository name includes the publisher. Repositories that need an account or accepted terms are logged and left out. The rules of section 3 are then applied to the answers. The read is complete once every page of every query for all four libraries has arrived. The recorded date is the UTC date on which the complete read began. If a technical failure stops a read before that, the failure is recorded, what had arrived is kept but not used, and the reading starts again from the first query for all four libraries, with a new recorded date. A restart never depends on what had arrived. The first complete read is the sample and is never repeated. A fault found later in processing it is corrected in the script and applied to the stored answers. The number of incomplete reads is reported. The queries are:

| Library | Queries (tag filter, or text contained in the repository name) |
| --- | --- |
| Ultralytics | Tag `ultralytics`; tag `ultralyticsplus` |
| YOLOv5 | Tag `yolov5` |
| Flair | Tag `flair` |
| PyAnnote | Tag `pyannote`; tag `pyannote-audio`; name `pyannote` |

3. The frozen trace file is not a source. Its repositories enter only if this listing and the order below select them, and they are traced again.
4. **Order of publishers.** In A.4 to A.6, a matching repository is one that belongs to the library and has at least one eligible file in the listing, both as in section 3, and that needs no account or accepted terms. This reading was fixed before any listing was read. For each publisher with at least one matching repository, compute the SHA-256 of the UTF-8 text `20261227|` followed by the publisher name in lower case. Sort by the hexadecimal result, smallest first, and take the first 100.
5. **Order of repositories.** Within each publisher, sort by the SHA-256 of `20261227|` followed by the full repository name in lower case, as in section 8. Take the first 3.
6. **Official publisher.** The following publishers are always included, in addition to the 100 and with all their matching repositories: `ultralytics` for Ultralytics and YOLOv5, `flair`, and `pyannote`.
7. The numbers 100 and 3 are practical choices by the author. They are the same for every library and are not changed after any count is seen. Publishers or repositories lost later are not replaced.
8. The exclusions in section 3 and the duplicate rules in section 4 apply.

**B. Files that cannot be traced.**

1. Every selected eligible file gets a new trace with imports, builtins and invocations. Files are parsed and never executed.
2. If any eligible file of a repository cannot be fully traced, the repository is excluded from all Experiment 2 calculations and logged with its reason.
3. The number of such repositories is reported per library.
4. **Technical failures after the listing.** This covers reading file hashes and cards, downloading and tracing, also for the settings case. A lost connection, a server error, a request limit, a damaged download, or a machine or program that stops without a result is a technical failure. It never excludes a repository by itself. The step is repeated for the same repository or file at the same revision. The repository is left out and named only after 5 failed attempts, at least one hour apart, each made while the same step worked for another repository or file. If only the model card cannot be read, the repository stays in, the remaining link rules apply and the gap is logged, as in section 4. Section 11 sets the same number of attempts for the analyzer. Automatic repeated requests within one attempt are not counted separately. An answer that something does not exist or needs an account is not a technical failure, and neither is a finished trace that reports a problem or a file that reaches a limit in part G. Such a result is not repeated, and neither is a successful one. A repeat never depends on the content of a file or trace. All failed attempts are recorded and their number is reported.

**C. A missing static policy.**

1. If P5 is still missing for a library after the 5 attempts in section 11, P6 and the rescue rate are not calculated for it. They are not replaced by P4 or by zero.
2. Such a library still counts towards the data gate. Because its rescue rate is unknown, the condition "in every qualifying model library" is not met, so neither "adds little" nor "no benefit observed" can be reported. "Static analysis helps" can still be reported if two other libraries meet its rule. If the data gate is met and "static analysis helps" is not, the label is "inconclusive", because section 8 gives that label whenever T6 is not met. The report then states that a missing policy prevented T6 from being assessed.

**D. Link rule 4.**

1. Section 4 applies as registered: two people decide every new statement, the second without seeing the first's decisions. Amendment 2 covers the Experiment 1 statements only. There is no AI fallback. Without two people, no groups are fixed and Experiment 2 waits.
2. A statement that AI passes rated under Amendment 2 is decided again by two people if both of its repositories are selected. The AI rating is not used and not shown to them. Nobody decides a statement about two repositories if they have seen an AI answer about the same two, even if the wording has changed since. The author has seen such answers, so another person takes the author's place for these statements. Sara Bafna, the author, cannot decide pairs that AI rated before, without exception. Linking of these pairs waits until two eligible independent human reviewers are available who have seen no AI answer about them. Until then, no groups are fixed and Experiment 2 waits, as in D.1. This point was written after Experiment 1 had shown that two pairs left unresolved there, foduucom and keremberke with the official Ultralytics repository, decide the Ultralytics verdict. It returns to the registered rule.
3. Before finishing, neither person sees an AI answer about the statements to be decided, the other's decisions, or any publisher groups, imports or coverage of the Experiment 2 dataset. Each declares in writing, before the answers are compared, what they had seen, including Experiment 1 groups and results.

**E. Open readings.**

1. **"Too narrow".** It is calculated for the permissions missed by P4 and for those missed by P6, for all qualifying libraries together and for each one, and with a name missing from both lists counted once and counted twice. The finding is reported only if every reading gives it. If the readings differ, all are shown and no finding is claimed. If two people have not labelled the causes, the finding is not reported. The Experiment 2 decision does not depend on it.
2. **Repositories already seen in Experiment 1.** The decision uses all selected repositories, because section 8 makes no exception. This is a choice of reading. Their results are also shown separately, as section 1 requires, and the decision is calculated again without them, labelled exploratory. If the two differ, or no decision is possible without them, both outcomes are stated together wherever the decision is reported.
3. **Names of calls.** Calls are compared under the name written in the file. The enforcer uses the name Python gives at run time, which can differ. This is reported as a limit of coverage.
4. **"The exact PickleBall repository commit"** is Columbia's `9f69c87af77806421350bccf26bf8152852ae3b9`. P2 stands for the original PickleBall, so the fork's own edits stay out.

**F. Transformers settings case.**

1. The manifest entry uses `src/transformers` at release 5.27.1 (commit `7c10499824af65dad91c0f7e0122ab6282d5994c`), the latest stable release on 29 December 2026, which is the only reason for this choice. The class is `TrainingArguments` in `training_args.py`, with the graph option off, as for the four pilot libraries. This was fixed after the names that P4 misses in this case were known.
2. Its data are the 155 repositories of Experiment 1, traced again. A.3 does not apply to this case. All of them were seen in Experiment 1, with P4 coverage of 90.5%, and every report of this case says so. No new settings files are searched for.
3. Each is traced at the revision recorded for Experiment 1 in `pilot/data/hf_snapshot/hf_metadata.json`, not at a later one. That file has a revision for 150 of the 155. One of these, `PlanTL-GOB-ES/longformer-base-4096-bne-es`, has no `training_args.bin` at that revision and is left out under section 3, so 149 remain. Five others could not be reached without an account on 29 December 2026. They are left out, named in the report and not replaced, and so is any repository that can no longer be reached at its recorded revision. The older trace file records no revision, so the imports may differ from those in Experiment 1.
4. It stays supporting evidence and counts towards no decision.

**G. Machines.**

1. The study has no budget. Model files are downloaded and read only on disposable Linux machines that cost nothing, never on the author's own computer. They are read as data and never loaded. Each file is deleted once its trace and SHA-256 are recorded.
2. The sample is not made smaller to save cost.
3. A file larger than 10 GB is not downloaded, because the free machines have 14 to 16 GB of disk and memory. It counts as a file that cannot be traced, so B.2 applies, and it is named in the report. The limit is the same for every library and is fixed before any file size in the new listing is seen.
4. The operating system, processor, memory and container of every step are recorded, as section 11 requires.
5. The listing, file hashes and model cards of the new repositories are read as text, without an account, on the author's computer or on a disposable machine that costs nothing. This extends section 4, which covers the 189 repositories of Experiment 1.
6. The revision of each repository is recorded with the listing. Hashes, card and files are all taken at that revision. If it can no longer be reached, the repository is left out and named. For the settings case, F.3 applies instead.
7. A file in zip format whose main pickle unpacks to more than 2 GB (2 × 1024³ bytes) counts as a file that cannot be traced, so B.2 applies, and it is named in the report. The same applies to a file whose tracing needs more than 8 GB of memory or more than 1,700 seconds. These limits protect the machine against harmful files. They were fixed before any Experiment 2 file was read.
8. Limit to report: if an official repository is left out because it needs an account or cannot be traced, its fine-tunes cannot be linked through it. The number of publisher groups and P4 coverage can then be too high.

**What this amendment does not authorize.** Collecting the listing, tracing files and running Experiment 2 each need a separate go-ahead.

## Script Correction 3 — Labelling page for link rule 4

- **Date:** 30 December 2026
- **Recorded by:** Sara Bafna
- **Scripts corrected:** `exp2_labelling.py`, with its tests and `EXPERIMENT-2.md`.
- **Reason:** saved answers could still be edited on the page and saved again. The declaration had no question of its own about this study's GitHub pages and project files, or about knowing who the other labeller is. This was found in a check of the page for a third labeller.
- **Corrections:**
  1. "Save my answers" locks the answers and shows their SHA-256 as a code. The file to hand in is downloaded with a second button and is the same every time. `receive --code` refuses a file that does not match a code sent before.
  2. Two declaration questions are added: whether a labeller had read this study's GitHub pages or project files, and whether they know or have guessed who the other labeller is. The answers are recorded.
  3. Added condition for labeller 3 only: a person who had read this study's GitHub pages or project files is not eligible. The page says so, the saved file keeps it, and `receive` does not accept the file. It is kept as a record and never compared, and another person can take the place. If this is first stated on the second page, after a first page of the same person was accepted, the comparison stops. Sara Bafna set this condition on 30 December 2026. It goes further than Amendment 4, D.3, because AI answers are public in these places. For labellers 1 and 2 the answer is recorded without a stop: labeller 1 is the author, and labeller 2 had reviewed earlier preparation work (Deviation Note 1, D). The stops of D.3 apply to all three as before.
  4. The questions say that Experiment 1 is the earlier part and Experiment 2 the current part.
- **Scope:** apart from the added condition for labeller 3, nothing in section 4 or Amendment 4 changes. What is decided, who decides which pair, how answers are compared and how differences are settled stay the same. Having seen Experiment 1 results is still only declared.
- **What was known:** no real labelling page had been made, and no third labeller had been chosen. The Experiment 1 results were known and were not used for the correction. The one public listing had been read on 30 December 2026, with its numbers of repositories and publishers. It was also known that some pairs rated by AI in Experiment 1 appear again, so that a third labeller is needed. That is why the page was checked. No pair or statement was used for the correction. No labelling answer, trace, coverage or other result of Experiment 2 existed, so there are no results before and after it to compare.
- **Validation:** made-up data only. 265 tests passed before the correction and 270 after it.

## Script Correction 4 — Repeated quotations on the labelling page

- **Date:** 30 December 2026
- **Recorded by:** Sara Bafna
- **Scripts corrected:** `exp2_labelling.py`, with its tests.
- **Reason:** the size of the draft list prompted this correction. For the repositories of the listing of 30 December 2026, link rule 4 lists 4,356 statements, against 40 in Experiment 1. Very general model names, such as "Pyannote" or "segmentation", make one quotation count for many models. A check also showed that a reloaded page sometimes came up empty in Chrome, with its answers and lock missing, about twice in 100 reloads under load.
- **Corrections:**
  1. A quotation on one model's page is shown once, together with all models it could be about. In the draft these are 1,705 boxes, the largest with 16 models. The labeller ticks yes for single models and then confirms in one step that the answer is no for every model without a tick. Nothing is ticked beforehand. In the saved file, every no that came from this confirmation says so and names its box and the number of models in it (`shared_no`). A file whose marks do not fit the page is refused when it is handed in. The published counts (`labelling_counts.json`) list these statements for each labeller, without names or reasons, and count those where the other person answered yes. The deciding words and the reason are written once and belong to the box, so a no can carry the words written for a yes beside it. "Wording unclear" is ticked for single models.
  2. The page keeps a second copy of the answers in the browser tab, so that they survive a reload. The instructions say what to do if a page comes up empty.
- **Scope:** the list of statements is not shortened. The saved file still holds one yes or no for every statement and labeller, and comparison, discussion and all declarations stay the same.
- **Limit to report:** a labeller can miss a model in a long list, and the one confirmation then records it as no. A missed yes can leave two copies unlinked. Both labellers use the same boxes, so both can miss the same one. The number of publisher groups and the coverage can then be too high. The sensitivity check of section 5 does not detect a missed yes, because it covers only pairs recorded as unresolved. The report states how many no answers came from a shared confirmation, for each labeller and for both together.
- **What was known:** the listing, file hashes and model cards had been read, and the draft statements had been counted by library, source and model name. No statement had been judged for Experiment 2. Five are identical to statements that AI rated in Experiment 1. The Experiment 1 results were known and were not used for the correction. No labelling answer, trace, coverage or other result of Experiment 2 existed, so there are no results before and after it to compare.
- **Validation:** made-up data only. 270 tests passed before the correction and 272 after it.

## Amendment 7 — Link statements that cannot change a publisher group

**Date:** 30 December 2026. It applies from its approval. The commit that adds it to this file states the UTC date and time of the approval in its message.
**Approved by:** Sara Bafna, sole author, in the project chat
**Drafted by:** an AI model (Claude), which also knew the Experiment 1 results.
**Results seen:** the Experiment 1 results and the Experiment 2 listing of 30 December 2026 were known. So was the length of the list of rule 4 statements for that listing: 4,356, against 40 in Experiment 1. A script had applied link rules 1 to 3 to the listed files and counted that 2,706 of these statements lie inside one group. An earlier faulty run of it also showed numbers of links by rule. The first tracing batch had run, with 11 files traced. When this text was written, no trace content, coverage or other result of Experiment 2 had been used for it, and no statement had been judged for Experiment 2. At the approval, on 30 December 2026 at 19:44:47 UTC, more was known. Tracing batches 1 and 2 had run, and batch 3 had been running since 19:27:19 UTC. The saved copy of the traces held 241 of the 1,170 listed files at 19:45:13 UTC. One further file had been refused with HTTP 401. It was counted as closed, and its repository, one of the 138 for Ultralytics, was left out. The analyzer had failed on the Transformers settings case at its memory limit of 13 GB, and no policy existed for that case. Scripts had read the saved traces to count them and to check that they are complete. Nothing in the traces was used for this text, which had been finished before batch 3 began. No statement had been judged for Experiment 2, and no coverage, rescue or other result of it had been calculated.
**Status:** this rule is not preregistered. It was written because the list turned out to be long. Every report of Experiment 2 says so. An earlier wording was approved on 30 December 2026 at 11:25 UTC and taken back at 11:35 UTC, because two sentences on its consequences were not exact. It was never applied.
**Reason:** two people would spend hours on answers that cannot change any result. Groups are connected sets of publishers. One more link between two members of the same set does not change the set.
**Applies to:** link rule 4 in the Experiment 2 dataset. Experiment 1 is not affected.
**Not changed:** the four link rules, the generic file names, who decides which statement, two independent decisions for every statement that is decided, the discussion of differences, the declarations, Amendment 4, D.3, the publisher hold-out, the data gate, hypotheses, metrics, thresholds and the order of the decision.
**Replaces:** in section 4, "Each then decides yes or no for every statement" and the content of the list `rule4_candidates.csv` hold for the statements that remain under part A. The same goes for "two people decide every new statement" in Amendment 4, D.1 and "is decided again by two people" in D.2. The right to add missed statements is limited by B.4.
**Numbering:** numbers 5 and 6 are kept for drafts about Experiment 3.

**A. Which statements are decided.**

1. When all selected files are traced and before any labelling page is made, a script calculates the publisher groups of each library from shared publishers and link rules 1 to 3 alone. These are the *first groups*.
2. A statement whose two repositories are in one first group is a *left-out statement*. It is not given to the labellers, gets no decision and makes no rule 4 link.
3. The same holds for such a statement if a labeller adds it. It is kept in the saved answers and is not decided.
4. Every other statement is decided as registered.
5. A rule 4 answer never shortens the list. If answers connect two repositories, the remaining statements about them are still decided.

**B. What labellers can see.**

1. Until all final decisions are in place, no file with first groups or left-out statements is written. The script calculates them again in memory each time. It writes one check value, the SHA-256 over all withheld lists together, to `pilot/data/exp2/rule4_withheld.sha256.json`, and stops if a later calculation does not fit it.
2. Once all final decisions are in place, the script writes `rule4_not_asked.csv` (the left-out statements), `groups_before_rule4.csv` (the first groups) and `rule4_rated_before.json` (the pairs that AI rated in Experiment 1, names only) to `pilot/data/exp2/`. Anyone can then check them against the check value. `rule4_candidates.csv` lists the statements to be decided from the start.
3. The labelling pages, their data, the messages and the saved files name no first group and no left-out statement. The page says that its list is shorter than the registered rule describes.
4. The model cards inside a page do not contain the passages of card statements that the search listed, whether decided or left out. One marker, the same for all, stands in their place. Every quotation to be decided is shown in full, and is put back in its place when its card is opened. A labeller can add a missed statement from the text that is shown, but not from a hidden passage.
5. This does not remove every hint. The cards and the search script are public, so someone who runs the script on the public cards, or calculates the links, can work out the left-out statements and with them parts of the first groups. A reader of a page can also count more markers than quotations in a card, can see both names if one quotation mentions a decided and a left-out pair, can see in the list of models that two names or publishers are alike, and can notice that an added statement does not come back. Until all answers are handed in, labellers must not work out left-out statements or groups, by hand or with a script, and must not run the link calculation themselves. A labeller who did so says so in the declaration, which already asks about groupings. Amendment 4, D.3 then applies as before.

**C. Consequences.**

1. For the same answers to the remaining statements, these stay the same whatever the answers to left-out statements would have been: publisher groups, folds, coverage, recall, rescue, C1, the data gate, the decision and the H3 sample.
2. These records can be shorter: the lists of statements and decisions; the list of rule 4 links; the reasons noted for a merge; the number of statements decided or unresolved and the list of unresolved pairs in the reports. If every unresolved pair of a library is a left-out one, the rows "unresolved pairs linked" for that library in the tables of coverage, results and permission counts are missing. If this holds for all libraries, that check is also missing from the decision file and the summary. These rows and this check would have repeated the main result exactly, because no group changes.
3. Section 4 accepts a yes on a `base_model` row only together with a yes on a card or name statement about the same two repositories, and otherwise the script stops. For a left-out statement there is no answer, so this stop cannot arise there, although it could with the full list. For every statement that is decided, the rule and the stop stay as registered.
4. Hiding passages (B.4) takes context away from the reader of a card and can hide a mention that the search did not list. A link missed in this way would leave too many publisher groups. P4 coverage could then be too high and the added value of static analysis too low. This limit is reported.
5. The results summary gives the number of left-out statements and says that the list of rule 4 links is not a full list of stated relationships. The number is known only after tracing. For the listing, 1,650 of 4,356 statements remained.

**What this amendment does not authorize.** Making the real labelling pages, committing the changed scripts and any AI rating of these statements each need a separate go-ahead.

## Amendment 8 — A pair that nobody decides, calculated both ways

**Date:** 30 December 2026. It applies from its approval, and only together with an approved Amendment 7.
**Approved by:** Sara Bafna, sole author, in the project chat
**Drafted by:** an AI model (Claude), which also knew the Experiment 1 results.
**Results seen:** the Experiment 1 results were known, including that two pairs left unresolved there decide the Ultralytics verdict. The Experiment 2 listing, the number of link statements in it and the number of pairs that this amendment concerns (one) were known. The first tracing batch had run, with 11 files traced. When this text was written, no trace content, coverage or other result of Experiment 2 had been used for it, and no statement had been judged for Experiment 2. At the approval, on 30 December 2026 at 19:44:47 UTC, more was known. Tracing batches 1 and 2 had run, and batch 3 had been running since 19:27:19 UTC. The saved copy of the traces held 241 of the 1,170 listed files at 19:45:13 UTC. One further file had been refused with HTTP 401. It was counted as closed, and its repository, one of the 138 for Ultralytics, was left out. The analyzer had failed on the Transformers settings case at its memory limit of 13 GB, and no policy existed for that case. Scripts had read the saved traces to count them and to check that they are complete. Nothing in the traces was used for this text, which had been finished before batch 3 began. No statement had been judged for Experiment 2, and no coverage, rescue or other result of it had been calculated.
**Status:** this rule is not preregistered. It was written after the Experiment 1 results and after the Experiment 2 listing. Every report of Experiment 2 says so.
**Reason:** AI rated some pairs of repositories in Experiment 1. The author has seen those answers and may not decide these pairs. After Amendment 7, one such pair can still change a publisher group, and no third person is available to decide it. This rule needs no decision about the pair and treats both possible answers alike.
**Applies to:** link rule 4 in the Experiment 2 dataset, and the part of Experiment 3 that uses its publisher groups. Experiment 1 is not affected.
**Replaces:** for open pairs only, "Each then decides yes or no for every statement" in section 4, and in Amendment 4, D.2 the decision by two people and the waiting for them. It also replaces the use of a single set of publisher groups in sections 5 to 8, if there is an open pair.
**Not changed:** the author decides no pair that AI rated. No AI answer is used. Every other statement on the list is decided independently by two people, as registered. The four link rules, sample, hypotheses, formulas, thresholds, data gate, order of the decision and Amendment 4, D.3 stay the same.

**A. Terms and scope.**

1. *First groups* and *left-out statements* have the meaning of Amendment 7.
2. An *open pair* is two repositories of one library that AI rated under Amendment 2, that are both in the final Experiment 2 data, and that are not in one first group. A pair is counted for each library in which this holds.
3. A script finds the open pairs after all files are traced and before any labelling page is made. If there is none, this amendment has no effect, there is one calculation, and the report says so. If there are several, part C is applied to every combination of linked and not linked.
4. Open pairs are fixed at that point. If later human answers join the two repositories through others, both calculations give the same result. That is reported.

**B. No decision, and what the labellers see.**

1. Nobody decides a statement about an open pair. It is recorded as "not decided". It is not `unresolved`, because no two people disagreed about it.
2. A statement about an open pair is on neither labelling page. Its passage is hidden in the cards like the other listed passages (Amendment 7, B.4). An added statement about one stays in the saved file, is not decided, and gets the same message as one about a left-out pair.
3. *Locked* means that both labellers have handed in every page, including discussions, and that these files are recorded. Before that, no file, page, count, log, commit or message names an open pair or says which statements belong to it. The number of open pairs is known from this text. The number of statements not shown is given only as one sum, together with those of Amendment 7. The open pairs are covered by the check value described there.
4. After locking, and before any coverage is calculated, the script writes the open pairs to `pilot/data/exp2/open_pairs.csv`, and they are committed with the links and groups.
5. This is a rule, not a technical barrier. Someone who compares the sample with the public Experiment 1 files can find the pair. A quotation that is shown for another pair can also mention both of its names. Until locking, labellers must not try to find it, and must not run the link scripts themselves.

**C. Two calculations.**

1. *Not linked:* the links are those of rules 1 to 3 and of the final human answers. *Linked:* the same links and one more, between the two repositories of the open pair. Nothing else differs. Files, traces, P1, P2, P3, P5 and the class list of C1 are the same.
2. For each calculation, publisher groups are built again from its links as in section 5, and everything that depends on groups is calculated again. This includes the folds and the leakage check, P4, P6 and C1 for each fold and their permission counts, coverage, recall, missing permissions, rescue and rescued groups, learned-only gain, coverage under leave-one-model-out, the upper limits and intervals, the data gate and the decision. The formulas, thresholds and random seed are the same.
3. Every registered or amended check is also calculated both ways: the 59-entry core, two independent sources, all unresolved pairs linked, and without repositories of Experiment 1. In the check that links unresolved pairs, the open pair follows the calculation it belongs to.
4. "Too narrow" is reported only if it holds in both calculations under every reading of Amendment 4, E.1. The two people label the causes of every permission that P4 misses in either calculation. The list does not say which calculation it comes from.

**D. The decision.**

1. The two calculations *agree* if the data gate has the same result and the Experiment 2 decision has the same label. Then this label is the Experiment 2 decision. If the gate is passed in neither, the results are descriptive, as in section 8. If it is passed in only one, D.2 applies.
2. If they do not agree, no Experiment 2 decision is given. The report says: "No single decision: the outcome depends on a pair of repositories that nobody decided", and gives both outcomes with equal prominence. This is not "inconclusive", which keeps its registered meaning. It holds also if the two labels are "static analysis adds little" and "no benefit observed".
3. If they agree but the numbers differ, the decision stands. Both sets of numbers are shown in every table and figure for that library, named "pair not linked" and "pair linked". Neither is called the main one. Text and abstract give both values. A statement about that library is made only if it holds in both.
4. A check that gives different labels in the two calculations is reported with both. It does not withhold the decision, because section 8 gives checks no such power.
5. A different set of qualifying libraries with the same gate and label is reported and does not withhold the decision.

**E. Experiment 3.** Every step of Experiment 3 that uses publisher groups uses those with every open pair linked: which libraries have the minimum size, the H3 sample, and all policies learned without a group. Two possibly related models then do not count as two groups. H3 is calculated once. This is fixed before any model is chosen or loaded.

**F. No later decision.** From the approval of this amendment, no human or AI decision about an open pair is added, whatever the results are.

**G. Report.** The paper names the open pair after locking. It gives the reason, both calculations, the known direction of each and the effect of the rule on the decision, as in the disclosure text kept with this amendment.

**Known effects.** Linking takes training data from both groups, so P4, P6 and C1 cover the same or fewer of their repositories. The policies for all other groups do not change in the main calculation. There, coverage and rescue move by at most 2 divided by the number of publisher groups when the pair is not linked. This limit does not hold for the check with two sources. On made-up data, linking usually lowered P4 coverage and, where it changed rescue, usually raised it. So neither calculation is neutral alone. Requiring agreement treats them alike and can only withhold a decision. It does not withhold every label equally often.

**What this amendment does not authorize.** Changing or committing scripts, making real labelling pages, calculating coverage and running Experiment 2 or 3 each need a separate go-ahead.

## Exploratory Addition 1 — Experiment 2: names, limits and a learning curve

- **Date:** 30 December 2026
- **Approved by:** Sara Bafna, sole author, in the project chat
- **Applies to:** the report of Experiment 2, for the four model libraries, main analysis, publisher hold-out.
- **Not changed:** hypotheses, thresholds, sample, grouping, P1 to P6, C1, the raw comparison of names and all decision rules. The registered decision is calculated and reported first, from the names as written. Everything below is **exploratory**. It is reported whatever it shows, and it cannot change, replace or qualify the verdict.
- **What was known when this was written:** the Experiment 1 results; the Experiment 2 listing with its numbers of repositories and publishers; how PickleBall's analyzer behaves on made-up packages; PickleBall's published loading results; the names in PickleBall's published traces, where the two YOLOv5 repositories of Experiment 1 use the long form, and in the opening lines of its baseline YOLOv5 policy, which mixes both forms (preregistration, section 1); and a simulation with assumed rates. In that simulation, a true gain of zero with P4 coverage of 90% was labelled "inconclusive" in at least 97% of runs. That is the reason for parts A and C. No model file of the new sample had been downloaded or traced, and no publisher group, coverage or rescue of Experiment 2 existed. Static policies had been generated, but their content was not used here. At the approval, on 30 December 2026 at 19:44:47 UTC, more was known. Tracing batches 1 and 2 had run, and batch 3 had been running since 19:27:19 UTC. The saved copy of the traces held 241 of the 1,170 listed files at 19:45:13 UTC. One further file had been refused with HTTP 401. It was counted as closed, and its repository, one of the 138 for Ultralytics, was left out. The analyzer had failed on the Transformers settings case at its memory limit of 13 GB, and no policy existed for that case. Scripts had read the saved traces to count them and to check that they are complete. Nothing in the traces was used for this text, which had been finished before batch 3 began. A script had applied link rules 1 to 3 to the listed files to count link statements, so draft publisher groups had been calculated, but not the final ones. No statement had been judged for Experiment 2, and no coverage, rescue or other result of it had been calculated.

**A. Gain per library, with its limit.** For each library with a P5 policy, these are shown together: the rescue in percentage points, the number of rescued groups k out of G, and the one-sided 95% Clopper-Pearson upper limit for k out of G. A group is rescued if P6 covers at least one of its repositories that P4 does not. The mean rescue can never exceed k/G, so the limit also bounds the expected rescue. This treats groups as independent and the policies as fixed. It holds for each library separately, without correction for four libraries. The registered interval for 20 or more groups stays beside it. A small limit is not called "adds little".

**B. Names written in two ways.**

1. *The problem.* PickleBall's paper (extended version, arXiv:2508.15987v1, section 6.3.2, "Namespace inconsistency") reports that some YOLOv5 and YOLOv11 models "use inconsistent naming conventions". Its example is a policy with `yolov5.models.common.Conv` and a model that asks for `models.common.Conv`. Our plan compares names exactly and did not explain this.
2. *Effect on our numbers.* It can lower the rescue, because an analyzer name does not match the short name in a file. It can also raise it: P4 misses a permission that training files hold only under the other name, and P5 may have it as written.
3. *Side calculation.* If a name starts with `yolov5.models.` or `yolov5.utils.`, the leading `yolov5.` is removed. No other name changes. This is applied to the requests of every file and to P1 to P6 and C1 alike, in all four libraries, before P4 is learned. Coverage, rescue and part A are then calculated again and shown beside the registered values as "without the yolov5 prefix".
4. *Limits.* The rule was chosen because of a known failure of static policies, so it may favour them. It can also match a class of another project that uses the same short name. PickleBall's enforcer compares exact names, so this coverage does not show that a model would load. Older module paths inside Ultralytics are not mapped.

**C. C1 in the main table.** C1 stands beside P6 in the main coverage and rescue tables, marked exploratory, with part A calculated for it as well. Two counts are added: repositories covered by P6 and not by C1, and by C1 and not by P6.

**D. Learning curve.** It shows how coverage by P4 and P6 grows with the number of publishers learned from.

1. For each library, 200 random orders of its G publisher groups are drawn with one `random.Random(20261227)`, started anew per library. For each order, every group, taken by ascending group name, gets one `random()` value, and the groups are sorted by that value.
2. For each order and each held-out group, P4 is learned from the first n other groups in that order. P6 adds the unchanged P5. The sizes n are 0, 1, 2, 5, 10, 20, 40 and 80, where smaller than G − 1, and G − 1.
3. The curve is the mean coverage over held-out groups, then over the 200 orders. It is shown as a mean only, without an interval or test. At n = G − 1 it must equal the registered P4 and P6 coverage, and at n = 0 that of P1 and P5. Otherwise it is not reported.
4. It needs at least 5 groups and a P5 policy.

**E. Permissions on a published list of dangerous names.**

1. The list is `_unsafe_globals` in `picklescan/scanner.py` of picklescan 1.0.5 (PyPI wheel, SHA-256 `2abb3d4959a7ee9ccb1e1296db7c56f624bf6d345b93a0a9cf4185bc650dc2fd`). No later version is used.
2. A permission is on the list if its full name can be split at a dot into a module and a name such that the module's entry is `*` or contains exactly that name. If the module has no entry of its own, a `*` entry of a parent module counts.
3. For P1, P4, P5, P6 and C1, the number of different listed names is given separately for imports and for calls, as the lowest and highest number over the held-out groups. The listed names that are in P6 and not in P4 in at least one of these splits are printed. Names are used as written. For P1 the number is already known to be zero.
4. The list was made for a scanner. A listed name is not proof of an attack, and zero listed names is not proof of safety. This count is not a security result.

**What this addition does not authorize.** It changes no script and starts no step. The script for parts B to E is written, tested on made-up data and approved separately before any Experiment 2 coverage is calculated.

## Amendment 9 — No human labelling: Experiment 2 exploratory, no causes in Experiment 1

**Date:** 31 December 2026
**Approved by:** Sara Bafna, sole author, in the project chat, 31 December 2026, 06:29 UTC
**Drafted by:** an AI model (Claude), which also knew the Experiment 1 results.
**Results seen:** the Experiment 1 results, the Experiment 2 listing and the number of its link statements were known. Nearly all files had been traced, and 11 repositories were known to leave the sample because a file was closed or could not be fully traced. A script had calculated provisional publisher groups from the listing (rules 1 to 3), to estimate the labelling work for Amendment 7; the number of remaining statements was reported from it. No Experiment 2 coverage had been calculated, no statement had been decided for Experiment 2, and nobody had read an Experiment 2 policy.
**Status:** not preregistered. Written after the Experiment 1 results.
**Reason:** the registered plan needs two people for two tasks: link rule 4, and the causes of missing permissions. The author decided to skip this labelling in every experiment. **The author recorded no reason.**
**How it was decided:** on 30 December 2026, 20:09 UTC, the author chose a route without labelling. At 20:15 UTC the author chose instead that two people label everything. On 31 December 2026, 06:11 UTC, the author chose to skip the labelling. No Experiment 2 coverage existed at any of these times. The Experiment 1 results had been known since 29 December.
**Not changed:** the Experiment 1 results and its H1 verdict, the hypotheses, sample, exclusions, policies P1 to P6 and C1, link rules 1 to 3, the definitions of coverage and rescue, and all thresholds. No AI and no automatic rule takes the place of the two people.

**A. What this does to the earlier texts.**

1. *Section 4, rule 4, and Amendment 4, D:* rule 4 is not carried out. The sentence "Without two people, no groups are fixed and Experiment 2 waits" is replaced by part B. There is still no AI fallback.
2. *Amendments 7 and 8* were approved for the labelling on 30 December 2026. They stand in this file as a record and are not used. Amendment 8, E is replaced by part F.
3. *Exploratory Addition 1:* only part B (names without the `yolov5.` prefix) and part C (C1 beside P6) are used, in both calculations of part B below. Parts A, D and E are not calculated, because they build on the registered groups or belong beside a registered result.
4. *Amendment 4, A to C and E.2 to G* stay. For E.2, the repositories of Experiment 1 are counted separately. "Too narrow" (E.1) is not reported, see part I.

**B. Two calculations.** Publisher hold-out for each of the four libraries, with groups built as in section 5:

1. **Fewest links:** a shared publisher and link rules 1 to 3.
2. **Most links:** the same links, and one between every two repositories of a statement on the rule 4 list. The list is the one that the public script makes. It includes pairs that AI rated in Experiment 1; the ratings are not used. This is a calculation, not a claim that the models are related.
3. The Transformers settings case has no rule 4, so both calculations are the same there. It stays supporting evidence. Part J says which of its policies exist.
4. Everything is repeated with the 59-entry core.
5. Known beforehand: many listed pairs can join most publishers of a library into one group. With most links, P4 then learns little or nothing, the range is wide, and Experiment 3 may lose the library.

**C. What is reported.** For each library and policy, the number of repositories that are covered in **both** calculations ("in every case") and in **at least one** ("at most"). A repository is *rescued in every case* if P6 covers it with most links and P4 misses it with fewest links. It is *rescued at most* if P6 covers it with fewest links and P4 misses it with most links. No answers can give more than this number, but it may not be reachable. The same is given for C1 in place of P6. The mean coverage and rescue over groups and the number of permissions that P6 adds are shown for both calculations.

**D. Why these are limits.** The links that two people could confirm from the list lie between the two calculations. More links never add training data for a held-out repository. So its coverage by P4, P6 and C1 under any answers lies between the two, and P1, P2, P3 and P5 do not depend on links. This holds for each repository. It does **not** hold for the means over groups, because links also change the weight of each repository. It does not cover a relationship that the list missed, or one with a repository outside the sample.

**E. What may be said.**

1. **H2 is not tested as registered.** The report says so first. None of the labels "static analysis helps", "adds little", "no benefit observed" and "inconclusive" is given, and nothing is said about the data gate.
2. Allowed are statements about this sample, such as: "Of the n repositories in library L, P6 covered k that P4 missed, whatever the answers to the listed statements would have been, and at most m." Both numbers are always given together. No library is called settled.
3. No interval, upper limit or test is given, because the groups may not be independent.
4. The word "exploratory" stands in the title of every table and figure, in the text and in the abstract.
5. The two means are never called limits.

**F. Experiment 3.**

1. The groups and links of "most links" are used for the H3 sample, for every held-out policy and for the security tests. Two models that may be related then never count as two groups, and neither trains the policy that the other is tested with.
2. H3 is exploratory. Neither "supported" nor "not supported" is given, and none is stored. The report gives the number of groups, D as a count, and the table of covered and loaded models. It gives no Fisher test, interval or limit.
3. The minimum of 5 groups and 10 repositories decides who counts for a verdict. As there is no verdict, every library with at least 2 groups takes part. A library with one group is left out and named. If none has 2 groups, the H3 part is not run.
4. Amendments 5 and 6 stay, without the parts that lead to a verdict. The second count of Amendment 6, B, with loads stopped by our own limits counted as failed, is also given, without a verdict.

**G. Labelling later.** Whoever has seen the groups or the coverage can no longer label (Amendment 4, D.3). A later full analysis would need two other people. It would be reported as made after this result was known, and both would be shown.

**H. Order.** The two sets of links and groups are committed before any coverage is calculated. Coverage is calculated twice from clean copies, and a second, separately written script must give the same numbers. All results are reported, whatever they show.

**I. Causes of missing permissions.**

1. Section 7 and Amendment 3 order two people to label the cause of each permission that P4 misses in Experiment 1. There are 49 such pairs of repository and permission. This is not done. It is a deviation from the registered plan, decided after the Experiment 1 results were known.
2. The 49 pairs stay published without a cause in `pilot/results/exp1/missing_permissions.csv`. No percent agreement, kappa or count of causes is given. No AI label takes their place, and the paper does not say which cause is most frequent.
3. The causes have no part in H1 or its verdict.
4. For Experiment 2 no causes are labelled either. "Too narrow" is reported in no experiment.

**J. Static policies of the settings case.**

1. On 30 December 2026 the analyzer ran out of memory for this case with PickleBall's own setting, which allows Java 32 GB. The free machine has 15 GB. P2 failed in 5 of 5 attempts. P3 failed in 4, and the fifth was broken off by hand, so it has no complete record. P5 and P5 with the 59-entry core were not started. On other source code of the same size, a limit of 11 GB also ran out of memory.
2. The attempts of section 11 are completed with unchanged settings, before the inputs are committed. P2 keeps its record. P3 gets a new set of at most 5, and the broken-off attempts are kept and reported. P5 and P5 with the 59-entry core get at most 5 each. A policy that fails 5 times is reported as missing.
3. A missing policy, and P6 and rescue if P5 is missing, are called "not available" for this case and never zero. P1 and P4 are reported, and so is C1, whose class list needs only the source text and no analyzer.
4. The case counts towards no decision (Amendment 4, F.4). The four model libraries have all their static policies.

**What this amendment does not authorize.** Its approval starts nothing. Each of these needs a separate go-ahead: preparing the inputs (the attempts of part J, the class list, and both sets of links and groups), committing, pushing, calculating coverage, and starting Experiment 3. Whoever has seen the groups can no longer label.

## Data Note 1 — Model cards of Experiment 2 are not published

- **Date:** 31 December 2026
- **Recorded by:** Sara Bafna
- **What is left out:** the copies of 570 model cards that were read on 30 December 2026 for the link rules. Other people wrote them. 182 of them name no licence in their header (160 of these mention none at all), and 30 contain an e-mail address.
- **What is published instead:** the revision and SHA-256 of every card, in `pilot/data/exp2/hf_snapshot/hf_metadata.json`, and `exp2_cards.py`, which downloads the cards and keeps only those with the recorded SHA-256. The short quotations in the list of link statements stay, because they are the evidence for the links.
- **Effect:** none on the sample, links, groups or results. `exp2_first.py` still compares every card with its recorded SHA-256 before it calculates. If a card is later changed or removed at Hugging Face, a reader cannot repeat the step that makes the links, but can still use the published links and groups.
- **Experiment 1:** its model cards were published earlier and are not changed by this note.
- **What was known:** the links and groups existed. No coverage of Experiment 2 had been calculated.

## Amendment 5 — point 22: what counts as invoking a stand-in

**Date:** 30 December 2026
**Approved by:** Sara Bafna, sole author, in the project chat
**Results seen:** Experiment 1 results were known. This text does not use or depend on them.
**Applies to:** Experiment 3.
**Not changed:** hypotheses, thresholds, grouping rules and analysis methods.

**A. Basis.** `exp3_controlled_tests.py` (SHA-256 `be06d7e082250e033fa672c103371f78c94092f0415b1486f5aea65907f2829c`) performed 53 operations, 49 of them on a stand-in or a denied name and 4 on an allowed name or an extension code. It used PickleBall's unchanged enforcer (`enforce/enforce.py`, SHA-256 `586758c277b7ec7e954438d02d62652c7d2a96ddfacde2852eea898e23e6f5b8`) under Python 3.11.2 in an isolated container, with made-up names and one harmless Python function.

- Run of record: made once on 30 December 2026 at 18:13 UTC, after the authorization in section 12, in the PyAnnote loading environment. File `controlled-53-operations-python-3.11.2.csv`, SHA-256 `2d5a77f3e21efdc31bcf3202e092dc85bd7e41a570df60236899fbc3dacc4408`.
- Preliminary record of 29 December 2026: `preliminary-53-operations-python-3.11.2.csv`, SHA-256 `cafda9c3a881a3b9072185a99ff2defc23ffc54fdabea88f0573bb67e37a2d78`. The rule and the classes below were drafted from it. The run of record gave the same result for all 53 operations, apart from a memory address in one message.

The four loading environments have the same Python version and the same enforcer file.

**B. Rule.** The definition in section 7 becomes final:

1. An operation is an **invocation** if it enters code that the stand-in itself defines: `__call__`, `__getattr__`, or `__new__` on an existing stand-in.
2. Creating a stand-in is not an invocation.
3. An operation that Python completes or refuses before it reaches that code is not an invocation. If such a refusal stops the load, the load "stopped for another reason".
4. An invocation is **load-stopping** only if its error is what stops the load, directly or as the stated cause of a later error. If the library caught the error and a later, different error stopped the load, a person decides from the record and writes down why.

**C. What this means for the recorded operations.**

| Operations | Enters the stand-in | Stops the load | Class |
| --- | --- | --- | --- |
| Name read and never used. Stand-in stored in a list, set or dictionary | No | No | No invocation |
| Call of a denied function (REDUCE). It stops at the read of `__name__`, before any call | Yes | Yes | Load-stopping |
| Call of a function whose name is allowed and whose call is not | Yes, `__call__` | Yes | Load-stopping |
| Call of a stand-in by library code, without or with plain arguments | Yes, `__call__` | Yes | Load-stopping |
| New object of a denied class (NEWOBJ, NEWOBJ_EX) | Yes, `__new__` | No | Invocation, not load-stopping |
| State set on a stand-in (BUILD), `append`, `extend`, `add` | Yes | Yes | Load-stopping |
| Item set on a stand-in (SETITEM, SETITEMS) | No | Yes, `TypeError` | Another reason |
| Attribute read, `hasattr`, `getattr` with a default, `issubclass`, `copy`, `deepcopy` | Yes | Yes | Load-stopping |
| Index, `len`, iteration, `in`, arithmetic, order comparison, `int`, `float`, `with`, call with a keyword, deleting a missing attribute | No | Yes, a Python error | Another reason |
| Attribute set, `==`, `bool`, `hash`, `str`, `repr`, `format`, `isinstance`, `dir`, `__class__`, `__dict__` | No | No | No invocation |
| INST, OBJ and extension instructions. The enforcer refuses them for every name, also an allowed one | No | Yes, refused by the enforcer | No invocation. The security category is not set here (Amendment 6 H) |

**D. Effect.** H3 does not depend on this rule. A load that stops is a failed load whichever class applies. A load that goes on and passes the inference check is a load with stand-ins. The rule only decides between "load-stopping denial" and "inconclusive" in the security tests.

**E. Limits.** Other Python versions can differ. The tests are repeated if a loading environment uses another Python version than 3.11.2 or another enforcer file. If a class in part C then differs, a new dated amendment is needed.

## Amendment 6 — technical rules for loading in Experiment 3

**Date:** 30 December 2026
**Approved by:** Sara Bafna, sole author, in the project chat
**Results seen:** Experiment 1 results were known. These rules do not rest on them. No published model had been loaded. Before parts I and J became final, three things were known: the memory needed by generated files, the file sizes in the Experiment 2 listing compared with a 14 GiB limit, and that one listed file could no longer be downloaded without an account. The first Experiment 2 tracing batch had been run. No coverage, trace or link was used for these rules.
**Applies to:** Experiment 3.
**Not changed:** hypotheses, thresholds, grouping rules and analysis methods. Rules B, D, G.2, G.3, G.5, I and J settle cases that the registered text leaves open. They can decide which loads or groups enter H3.

**A. Limits.** Memory, processors, number of processes, disk space and time per load are set once, are the same for every policy and for the check without a policy, and are recorded with every load. They are fixed before the first real model file is loaded, including the check without a policy. After that, a limit changes only under B.

**B. Our own limits.** The registered text does not mention a time limit. A load that our time limit stops is recorded as "stopped by our time limit" and treated like lack of memory, as an infrastructure failure. A retry is allowed only after the limit was raised for that model under every policy and without a policy. Outcomes already reached within the lower limit stand. If the limit is still reached after the last retry, point 20 applies. *Reason:* Amendment 1 C calls a load failed only if an error was raised.

*This can favour H3.* The model loaded without a policy, so a load that reaches a limit only under the enforcer may be the enforcer's fault. If the model is covered, leaving it out removes a possible disagreement, also from the conservative D. With 61 groups and no other disagreement, three such models give 0 of 58, which can be "supported", instead of 3 of 61, which cannot.

Therefore the full H3 result is always shown a second time beside the first. Every group left out only because a load under a policy reached our time, memory, process or disk limit is put back, and that load counts as a failed load. This covers D, the conservative D, both limits, the Fisher test and the resulting verdict, for P4 and P6. The registered rules apply to it unchanged, so a model that loads under P4 and reaches a limit under P6 still needs a recorded cause. If the two verdicts differ, every place that reports H3 says so. The second result is descriptive and does not replace the registered verdict. These loads are also shown as failures beside the held-out compatibility and the false blocking rate.

**C. Inference check.** The calls of the `load_model` functions in PickleBall's loading scripts (`evaluation/enforcement/load*.py`), with their test inputs, on the processor and without network. Where a script fetches its input from the web, a local copy is used. Every input file is recorded with its SHA-256 and is the same for every policy. The check passes if no error is raised. It does not judge the output.

**D. Repository in two libraries.** It is tested once, with the first qualifying library in this order for which it has an eligible file: Ultralytics, YOLOv5, Flair, PyAnnote. This is the fixed order of the collection scripts. It applies before any load.

**E. Policies for security files.** Section 8 builds a policy without the model's own publisher group. If the publisher of a security file, or a repository linked to the file, is in the dataset, that group is left out. Otherwise there is nothing to leave out, and P4 and P6 are learned from all groups of that library.

**F. Attack effect.** For each security file, the expected effect and its observable sign are written down with the SHA-256, from the source that describes the file, before it is loaded. Without a described effect, a person decides from the recorded activity and writes down why. Until then no result is written, and if no decision is possible, the category is "inconclusive". If the file is also loaded without a policy and the effect does not appear there either, this is shown beside the result, because the policy then prevented nothing that was seen. The scripts do not make such a load. It would need its own go-ahead.

**G. Readings confirmed.**

1. H3 uses the qualifying model libraries only.
2. The whole H3 group is held out, also where it joins publishers across libraries.
3. A retry loads all files of the model again, and the last attempt counts. If a file had a genuine failed load in an earlier attempt and loads in a later one, both outcomes are shown beside the result.
4. In the check without a policy, a crash without an identified cause is repeated once, like an ordinary failure.
5. If one file has an infrastructure failure and another an unidentified crash, the model is not retried and the group is excluded.
6. For Amendment 1 E, both figures are shown: all excluded groups, and only those with another problem.
7. "Loading continued" means that the file opened, or that a stand-in was created and something else stopped the load later.
8. If an attack effect is seen but the enforcer did not process the file, the outcome is "not blocked", with a mark that the enforcer was not involved.
9. Load overhead: ten new processes with the policy and ten without, no warm-up, time to open the file through its library. The loads take turns: each of the ten rounds has one load without a policy and one under each policy, and each round starts with another of them.
10. An image is recorded by its image ID, and by its registry digest if it has one.

**H. Stops that the enforcer makes under every policy.** The enforcer refuses INST, OBJ and extension instructions for every name, also an allowed one. It also refuses to set the attributes `__name__` and `__module__`, whatever the policy says. Section 7 counts a test as blocked only if the policy refused the operation. Without an attack effect, such a stop is therefore "inconclusive", with its own count beside the table, and not a clean policy block. In the controlled tests, every name or call that the policy denied created a stand-in first. With this enforcer, the category "clean policy block" may therefore stay empty. For H3, the load stays a failed load, as section 8 says.

**I. A model that can no longer be downloaded.**

1. *Before the selection is locked (selection step 6):* step 5 applies. If one of its eligible files is unavailable, the repository is skipped. The skip is logged with the server's exact answer and the time, and the next candidate in the fixed order is used. A file counts as unavailable if the server says that it no longer exists, or that it needs an account or permission. A request limit, a server error or a lost connection does not make a file unavailable. The download is tried again later. If it still fails seven days after the first try, the file counts as unavailable, and all answers are logged. Seven days is a choice, not a result. Tries to download are not load attempts under point 19. Before and after the lock, a file with another SHA-256 than the recorded one is never used.
2. *After the selection is locked:* the model is not replaced (section 8). If a load under P4 or P6 is still missing and the file with the recorded SHA-256 cannot be obtained again, the group counts as an unresolved infrastructure failure, and point 20 applies. "Cannot be obtained" is decided as in I.1, and a newer version from the same repository does not count. A load that had already reached one of our limits is not missing. It keeps that outcome, and part B applies to it.
3. To make case 2 rare, and as far as the disk allows, the files of a possible or selected model are kept from its check without a policy until its loads under P4 and P6 are finished.

*Reason:* a missing file says nothing about the policy or the enforcer. *Effect:* the group leaves both D values for both policies, also in the second result of part B if a load is missing. *This can favour H3:* if the group counted as "not tested" instead, it would be a disagreement in the conservative D. The figure of Amendment 1 E therefore includes these groups as disagreements, and their number and any outcome already reached under the other policy are reported.

**J. A model too large for every available machine.**

1. The highest memory limit and the machine are written down before the first real model file is loaded. The limit is the same without a policy and under every policy. This highest limit is not raised later, also if a larger machine becomes available. J.2 and J.3 apply only if the records show that the container reached this limit itself. If the machine ran out of memory for another reason, point 19 applies.
2. *Before the selection is locked:* if the check without a policy runs out of memory at that highest limit, the cause cannot be addressed, so there is no retry. The candidate counts as "does not load" without a policy, as in Amendment 1 B.4, with lack of memory as the logged cause. The next candidate is used.
3. *After the selection is locked:* if the model passed the check without a policy but runs out of memory under a policy at that highest limit, there is no retry either, and point 20 applies. Part B puts the group back in the second H3 result and counts that load as a failed load. The outcome under the other policy stays as it is.
4. The report gives the number, library and file size of all candidates skipped for memory. It also gives the number of groups that have no usable repository because of this, and of groups left out under J.3.

*Reason:* the study has no budget for a larger machine. *Limit to state in the paper:* skipping large models makes the sample lean towards smaller ones, so H3 then says less about large models.
