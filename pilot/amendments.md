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
