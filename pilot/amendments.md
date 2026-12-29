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
