# Experiment 1: import coverage

Import coverage only. This is not evidence of compatibility or security.

Percentages give every publisher group equal weight. The counts in brackets are unweighted.

## Main results (publisher hold-out)

| Test case | Repositories | Groups | Cov(P1) | Cov(P4) | Headroom | Learned gain | Newly covered | H1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flair | 16 | 3 | 0.0% (0 of 16) | 26.2% (11 of 16) | 73.8% (5 of 16) | +26.2 points | 11 in 1 groups | No verdict (below minimum size); exploratory, see below |
| pyannote | 6 | 1 | n/a | n/a | n/a | n/a | n/a | No verdict (no primary split) |
| yolov5 | 2 | 1 | n/a | n/a | n/a | n/a | n/a | No verdict (no primary split) |
| ultralytics | 10 | 6 | 0.0% (0 of 10) | 50.0% (6 of 10) | 50.0% (4 of 10) | +50.0 points | 6 in 3 groups | Supported; differs under: unresolved pairs linked; exploratory, see below |
| transformers_settings | 155 | 119 | 1.3% (3 of 155) | 90.5% (142 of 155) | 9.5% (13 of 155) | +89.3 points (95% interval +83.8 points to +94.3 points) | 139 in 107 groups | Supported |

The Transformers settings case holds settings files, not models. Its verdict applies to settings files only.

**Link rule 4 was rated by two AI passes, not by two people as registered (Amendment 2). H1 outcomes of the model cases are therefore exploratory. The Transformers settings case does not use rule 4.**

**How to read the verdicts**

- A verdict describes the sampled publisher groups. It is not a significance test.
- “Little or no gain” describes the observed sample. It is not proof of the effect in the wider population.
- Verdicts are never pooled across test cases.
- ultralytics: with exactly 10 repositories, 2 newly covered publisher groups always give a gain of at least 11.1 points. The 10-point condition therefore never decides this verdict. “Supported” means only that learned permissions newly covered repositories from at least 2 publisher groups, and must not be presented as passing two separate hurdles.

Hypothetical links are a separate, secondary analysis (section below). Of 3 different assessable scenarios, 3 give the primary verdict. Scenarios with another verdict: none. Not assessable: 4. These neither support nor contradict it.

## Other metrics

| Test case | Cov(P4), leave-one-model-out (deliberately optimistic) | Leakage inflation, all groups | Leakage inflation, groups with 2 or more | Recall P1 | Recall P4 | P1 globals | P4 globals (min, median, max) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flair | 33.3% (14 of 16) | +7.1 points | +21.4 points (1 groups) | 53.5% (61 of 106) | 80.7% (93 of 106) | 131 | 138, 139, 139 |
| pyannote | 66.7% (4 of 6) | n/a | n/a (0 groups) | n/a | n/a | 131 | 143, 146, 146 |
| yolov5 | 100.0% (2 of 2) | n/a | n/a (0 groups) | n/a | n/a | 131 | 145, 145, 145 |
| ultralytics | 50.0% (6 of 10) | +0.0 points | +0.0 points (3 groups) | 25.7% (72 of 281) | 93.4% (259 of 281) | 131 | 177, 192.5, 193 |
| transformers_settings | 91.4% (144 of 155) | +0.8 points | +5.0 points (20 groups) | 22.7% (156 of 764) | 95.7% (750 of 764) | 131 | 155, 157, 157 |

## 95% intervals (test cases with at least 20 publisher groups)

| Test case | Quantity | Interval |
| --- | --- | --- |
| transformers_settings | P1 | 0.0% to 3.4% |
| transformers_settings | P4 | 85.1% to 95.4% |
| transformers_settings | gain | 83.8% to 94.3% |
| transformers_settings | inflation | 0.0% to 2.5% |

## Sensitivity checks

The H1 verdict comes from the main analysis only. These secondary results never replace it.

| Test case | Analysis | Groups | Cov(P1) | Cov(P4) | Learned gain | H1 rule outcome | Changes the H1 outcome |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flair | 59-entry core | 3 | 0.0% (0 of 16) | 26.2% (11 of 16) | +26.2 points | No verdict (below minimum size) | no |
| flair | 2 independent sources | 3 | 0.0% (0 of 16) | 0.0% (0 of 16) | +0.0 points | No verdict (below minimum size) | no |
| flair | unresolved pairs linked | 3 | 0.0% (0 of 16) | 26.2% (11 of 16) | +26.2 points | No verdict (below minimum size) | no |
| ultralytics | 59-entry core | 6 | 0.0% (0 of 10) | 50.0% (6 of 10) | +50.0 points | Supported | no |
| ultralytics | 2 independent sources | 6 | 0.0% (0 of 10) | 50.0% (6 of 10) | +50.0 points | Supported | no |
| ultralytics | unresolved pairs linked | 1 | n/a | n/a | n/a | No verdict (no primary split) | **YES** |
| transformers_settings | 59-entry core | 119 | 1.3% (3 of 155) | 90.5% (142 of 155) | +89.3 points | Supported | no |
| transformers_settings | 2 independent sources | 119 | 1.3% (3 of 155) | 90.5% (142 of 155) | +89.3 points | Supported | no |

## Hypothetical links (Ultralytics, secondary analysis)

**Hypothetical. These scenarios are not the H1 result and do not show that any link exists.** The primary grouping comes only from the preregistered linking rules and the recorded evidence.

| Scenario | Linked to the official group | Groups | Coverage difference | Change from primary | Newly covered groups | H1 rule outcome | Same groups as |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0 | none (primary, for reference) | 6 | +50.0 points | reference | 3 | Supported |  |
| S1 | bingsu | 5 | +52.0 points | +2.0 points | 3 | Supported |  |
| S2 | lewiswatson | 6 | +50.0 points | +0.0 points | 3 | Supported | S0 |
| S3 | keremberke | 5 | +40.0 points | -10.0 points | 2 | Supported |  |
| S4 | foduucom | 5 | +40.0 points | -10.0 points | 2 | Supported |  |
| S5 | bingsu, lewiswatson | 5 | +52.0 points | +2.0 points | 3 | Supported | S1 |
| S6 | bingsu, keremberke | 4 | +41.7 points | -8.3 points | 2 | Not assessable |  |
| S7 | bingsu, foduucom | 4 | +42.9 points | -7.1 points | 2 | Not assessable |  |
| S8 | lewiswatson, keremberke | 5 | +40.0 points | -10.0 points | 2 | Supported | S3 |
| S9 | lewiswatson, foduucom | 5 | +40.0 points | -10.0 points | 2 | Supported | S4 |
| S10 | keremberke, foduucom | 4 | +0.0 points | -50.0 points | 0 | Not assessable |  |
| S11 | bingsu, lewiswatson, keremberke | 4 | +41.7 points | -8.3 points | 2 | Not assessable | S6 |
| S12 | bingsu, lewiswatson, foduucom | 4 | +42.9 points | -7.1 points | 2 | Not assessable | S7 |
| S13 | bingsu, keremberke, foduucom | 3 | +0.0 points | -50.0 points | 0 | Not assessable |  |
| S14 | lewiswatson, keremberke, foduucom | 4 | +0.0 points | -50.0 points | 0 | Not assessable | S10 |
| S15 | bingsu, lewiswatson, keremberke, foduucom | 3 | +0.0 points | -50.0 points | 0 | Not assessable | S13 |

Of 3 different assessable scenarios, 3 give the primary verdict. Scenarios with another verdict: none. Not assessable: 4. These neither support nor contradict it.

## Permissions P4 misses (publisher hold-out)

The counting unit is one repository-permission pair. Counts per file are descriptive only.

| Test case | Pairs | Same misses counted per file | Agreement | Cohen's kappa | Agreed causes, pairs | Agreed causes, per file |
| --- | --- | --- | --- | --- | --- | --- |
| flair | 13 | 13 | not labelled yet | | | |
| ultralytics | 22 | 150 | not labelled yet | | | |
| transformers_settings | 14 | 14 | not labelled yet | | | |

## Repository pairs left unresolved by the AI ratings (link rule 4)

These pairs are not linked by rule 4. If one is really a copy of the other and they are in different groups, publisher hold-out coverage may be too high.

| Test case | Repository A | Repository B | Same group for another reason |
| --- | --- | --- | --- |
| flair | flair/ner-english-ontonotes | flair/ner-english-ontonotes-fast | yes |
| pyannote | pyannote/wespeaker-voxceleb-resnet34-LM | Revai/pyannote-wespeaker-voxceleb-resnet34-LM | yes |
| ultralytics | Anzhc/Anzhcs_YOLOs | Ultralytics/YOLOv8 | no |
| ultralytics | Bingsu/adetailer | Ultralytics/YOLOv8 | no |
| ultralytics | Bingsu/yolo-world-mirror | Ultralytics/YOLOv8 | no |
| ultralytics | Ultralytics/YOLOv8 | ultralyticsplus/yolov8s | yes |
| ultralytics | foduucom/stockmarket-pattern-detection-yolov8 | Ultralytics/YOLOv8 | no |
| ultralytics | foduucom/table-detection-and-extraction | Ultralytics/YOLOv8 | no |
| ultralytics | jameslahm/yoloe | Ultralytics/YOLOv8 | no |
| ultralytics | keremberke/yolov8m-table-extraction | Ultralytics/YOLOv8 | no |

## Exclusions

Every excluded row or file is listed in `data/exclusions.csv`.

| Reason | Entries |
| --- | --- |
| no traced files | 114 |
| repeated name with different traces | 8 |
| repeats an earlier row with the same traces | 34 |

## Gaps and limitations

- Hugging Face record unavailable for 5 of 189 repositories: DunnBC22/ibert-roberta-base-Abusive_Or_Threatening_Speech, Qiliang/bart-large-cnn-samsum-ChatGPT_v3, SenswiseData/bert_cased_ner, rungalileo/distilbert-sexism, vuiseng9/ov-gpt2-fp32-kv-cache.
- Model card could not be read for 4 repositories: pyannote/brouhaha, pyannote/embedding, pyannote/segmentation, pyannote/segmentation-3.0.
- No SHA-256 for an eligible file in 0 repositories.
- Link rule 4: 65 statements rated by two AI passes, not by people. They differed on 3.
- Possible missing traces are in `possible_missing_traces.csv`. They do not change any figure above.
- The trace file holds no builtins or invocations, so coverage may be overstated.
- Sample compared with section 3 of the preregistration: as expected.
- Changes after approval are listed with their dates in `pilot/amendments.md`.
