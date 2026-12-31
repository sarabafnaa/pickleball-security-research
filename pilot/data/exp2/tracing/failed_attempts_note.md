# Failed attempts that do not count under Amendment 4, B.4

Written 2026-12-30T23:02Z. `failed_attempts.json` (written as `traces.temporary.json`) stays exactly as the script wrote it.

In batch 4 our own network proxy refused the Hugging Face download address `cdn-lfs-us-1.hf.co`, because only `huggingface.co` and `us.aws.cdn.hf.co` were allowed. This says nothing about the files or about Hugging Face. The script marked these 4 entries with `"counts": true`. **Under B.4 they are not counted as attempts:**

| Entry in failed_attempts.json | Time |
| --- | --- |
| `pyannote-community/speaker-diarization-community-1/8a527374977391da736e0daaef26855d949d9685/embedding/pytorch_model.bin` | 2026-12-30T21:05:33+00:00 |
| `pyannote-community/speaker-diarization-community-1/8a527374977391da736e0daaef26855d949d9685/segmentation/pytorch_model.bin` | 2026-12-30T21:08:36+00:00 |
| `zjl1998/speaker-diarization-community-1/c148fd16588dea4d50afdcd4c225ea5c50d7e769/embedding/pytorch_model.bin` | 2026-12-30T21:25:05+00:00 |
| `zjl1998/speaker-diarization-community-1/c148fd16588dea4d50afdcd4c225ea5c50d7e769/segmentation/pytorch_model.bin` | 2026-12-30T21:28:08+00:00 |

The script itself still counts them. If one of these files reaches 4 counted entries there, tracing stops before the next try, because the script would otherwise exclude its repository after fewer real attempts than B.4 requires.
