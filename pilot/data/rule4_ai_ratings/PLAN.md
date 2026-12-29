# Plan for the AI ratings of link rule 4

Written on 29 December 2026 **before any of these ratings was made**. SHA-256 and time are in `../RUNNING-LOG.txt`.

**Who wrote it.** Claude, in the session that also did the G5 preparation. That session knew the provisional groups, how links affect H1, and its own earlier assessment of the 40 statements. The raters below are given none of this.

**Raters.** Two separate AI passes, A (Claude Opus) and B (Claude Sonnet), each started without this conversation. Both are Claude models from one company. They are not human, and they are not called independent.

**What they get.** The folder `input/`: the task, the two registered paragraphs on rule 4, the 40 statements, the list of repositories, and the full cards. No groups, hypotheses, import lists, coverage, earlier assessments, or criteria from Sara Bafna.

**What they give for each statement.** `yes` or `no`, the exact deciding words, a reason, a confidence, and whether the registered wording leaves the statement unclear. They also list missed statements. All valid ones (exact words, two different repositories of one test case, not listed yet) are merged and rated by both in a second round, without saying which pass found them.

**Combining rule, applied by script.**

| Ratings | Final |
| --- | --- |
| Both `yes`, neither marks the wording unclear | `yes` |
| Both `no`, neither marks the wording unclear | `no` |
| Anything else | `unresolved` |
| `base_model` row that would be `yes`, but its pair has no `yes` on a card or name row | `unresolved` |

The passes do not discuss. No rating is changed or repeated because of its content. A pass is repeated only if its output is incomplete or breaks the format, or if it opened other files. Every attempt is kept.

**Effect of `unresolved`,** as registered: no link in the primary analysis, linked in the sensitivity analysis.

**Earlier assessment.** `../ai-assisted/AI-assisted-assessment.csv` decides nothing. Differences from the final ratings are reported.
