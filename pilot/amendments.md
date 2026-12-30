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
