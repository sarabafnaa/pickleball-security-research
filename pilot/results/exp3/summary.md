# Experiment 3: loading and security

## H3, exploratory: does coverage stand in for loading?

**Exploratory. Link rule 4 was not carried out, so H3 was not tested as registered and has no verdict.** The publisher groups link every pair on the full list of that rule. No test, interval or limit is given.

Fixed before policy testing: 45 publisher groups. Tested under both P4 and P6: 45. Not processed by the enforcer: 0. Unresolved infrastructure failure: 0. Crash without an identified cause: 0.

P4 and P6 are tested separately on the same models. The results are not pooled.

D is the number of groups in which coverage and loading disagree. The conservative D also counts the groups whose file the enforcer did not process.

| Policy | D | Conservative D | Covered loads | Covered fails | Uncovered loads | Uncovered fails | Models that load with stand-ins | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P4 | 20 of 45 | 20 of 45 | 24 | 19 | 1 | 1 | 1 | none |
| P6 | 20 of 45 | 20 of 45 | 24 | 19 | 1 | 1 | 1 | none |

**The same with loads that our own limits stopped counted as failed loads.** Groups put back: 0.

| Policy | D | Conservative D |
| --- | --- | --- |
| P4 | 20 of 45 | 20 of 45 |
| P6 | 20 of 45 | 20 of 45 |

**The same with excluded groups counted as disagreements** (Amendment 1, E):

| Policy | Counted as disagreements | Groups | Conservative D would be |
| --- | --- | --- | --- |
| P4 | all groups left out | 0 | 20 of 45 |
| P4 | only groups with a failed load, an unprocessed file or an unidentified crash | 0 | 20 of 45 |
| P6 | all groups left out | 0 | 20 of 45 |
| P6 | only groups with a failed load, an unprocessed file or an unidentified crash | 0 | 20 of 45 |

Groups in the sample without a usable model, left out before policy testing: 12. Skipped candidates: 22.

Libraries without a group in the sample: pyannote.

## Models that disappeared or were too large (exploratory)

Groups left out of H3 because a file could no longer be downloaded: 0. Amendment 1, E counts them as disagreements. This can favour H3.

Candidates skipped because they need more memory than the limit: 0. Groups without a usable model in which this happened: 0. Groups left out because a load under a policy reached the memory limit: 0. Skipping large models makes the sample lean towards smaller ones.

## Loading, per library (descriptive, exploratory)

Models that open with stand-ins and pass the inference check count as loading.

| Library | Policy | Held-out compatibility | False blocking | Clean load | Load with stand-ins | Failed load | Not processed | Infrastructure or unidentified | Of these, stopped by our own limits | False blocking if those counted as failed | Policy missing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flair | P1 | 0 of 23 | 23 of 23 | 0 | 0 | 23 | 0 | 0 | 0 | 23 of 23 | 0 |
| flair | P2 | 3 of 23 | 20 of 23 | 1 | 2 | 20 | 0 | 0 | 0 | 20 of 23 | 0 |
| flair | P3 | 3 of 23 | 20 of 23 | 1 | 2 | 20 | 0 | 0 | 0 | 20 of 23 | 0 |
| flair | P4 | 5 of 23 | 18 of 23 | 4 | 1 | 18 | 0 | 0 | 0 | 18 of 23 | 0 |
| flair | P5 | 0 of 23 | 23 of 23 | 0 | 0 | 23 | 0 | 0 | 0 | 23 of 23 | 0 |
| flair | P6 | 5 of 23 | 18 of 23 | 4 | 1 | 18 | 0 | 0 | 0 | 18 of 23 | 0 |
| ultralytics | P1 | 0 of 18 | 18 of 18 | 0 | 0 | 18 | 0 | 0 | 0 | 18 of 18 | 0 |
| ultralytics | P2 | 15 of 18 | 3 of 18 | 15 | 0 | 3 | 0 | 0 | 0 | 3 of 18 | 0 |
| ultralytics | P3 | 15 of 18 | 3 of 18 | 15 | 0 | 3 | 0 | 0 | 0 | 3 of 18 | 0 |
| ultralytics | P4 | 18 of 18 | 0 of 18 | 18 | 0 | 0 | 0 | 0 | 0 | 0 of 18 | 0 |
| ultralytics | P5 | 0 of 18 | 18 of 18 | 0 | 0 | 18 | 0 | 0 | 0 | 18 of 18 | 0 |
| ultralytics | P6 | 18 of 18 | 0 of 18 | 18 | 0 | 0 | 0 | 0 | 0 | 0 of 18 | 0 |
| yolov5 | P1 | 0 of 4 | 4 of 4 | 0 | 0 | 4 | 0 | 0 | 0 | 4 of 4 | 0 |
| yolov5 | P2 | 1 of 4 | 3 of 4 | 1 | 0 | 3 | 0 | 0 | 0 | 3 of 4 | 0 |
| yolov5 | P3 | 1 of 4 | 3 of 4 | 1 | 0 | 3 | 0 | 0 | 0 | 3 of 4 | 0 |
| yolov5 | P4 | 2 of 4 | 2 of 4 | 2 | 0 | 2 | 0 | 0 | 0 | 2 of 4 | 0 |
| yolov5 | P5 | 0 of 4 | 4 of 4 | 0 | 0 | 4 | 0 | 0 | 0 | 4 of 4 | 0 |
| yolov5 | P6 | 2 of 4 | 2 of 4 | 2 | 0 | 2 | 0 | 0 | 0 | 2 of 4 | 0 |

The row "native weights_only", if present, is PyTorch's own loader with its own list. It is not P1.

Files that failed in an earlier attempt and loaded in the last one, which counts:

None.

## Security tests (exploratory)

A load-stopping denial is not a clean policy block, and neither it nor a denial with a stand-in proves that an attack was prevented. Point 22 is applied as the amendment sets it: only operations that enter the stand-in's own code count.

## Decisions recorded by a person

None.

## Limits

- Loading results apply to the tested files, versions and inference checks only.
- Security tests cover known cases. No policy or loader is shown to be safe.
- The file under test runs in the same process as the observer, so a hostile file that runs code can write false events. In the security tests, the attack effect rests on the marker and the written files, which are measured outside that process.
- Load times cover opening the file through its library, in a new process each time.
