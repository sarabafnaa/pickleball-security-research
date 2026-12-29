# Exact prompts and settings of the two AI passes

`FOLDER` stands for each pass's own copy of the input folder. Both passes got the same words.

| | Pass 1 (files `-A`) | Pass 2 (files `-B`) |
| --- | --- | --- |
| Model reported by the service | `claude-opus-5-6` | `claude-sonnet-5-6` |
| Program | Claude Code 2.1.358, subagent | Claude Code 2.1.358, subagent |
| Effort setting | medium | medium |
| Date | 29 December 2026 | 29 December 2026 |
| SHA-256 of the full transcript | `bad26cf954409f33fe3fade3dd376a9894b62f0089d71c0b3e718839a4694e3f` | `7163dca94aa1ff7c5b4818fd47699db28d6fd3a6cce693ac1e98a0ac28d27765` |

The full transcripts stay in the private project record, because they hold personal and account details. They include the four project messages and the status note that the program added. The service gives no more exact model build than the names above.

## Round 1

```text
Do the task in FOLDER/TASK.md. Read that file first, then statements.json, repositories.json and every card in cards/ in the same folder. Use only the files in that folder. Do not open, list or search anything else on this computer, no project folder, no memory, no web. Judge by reading, not with a script that assigns answers. Write the resulting JSON object to FOLDER/output.json and check that it is valid JSON with one rating for every statement. Your final message should say only that the file is written, or what went wrong. Do not include any answers in it.
```

## Round 2

The first line was added by the program.

```text
The coordinator sent a message while you were working:
Second round of the same task. Rate the added statements in FOLDER/statements-round2.json by the same rule and rating fields in TASK.md. They were merged from both raters' lists and nobody has rated them. Being on the list says nothing about the right answer. Do not change your first output and do not open anything outside your folder. Write {"ratings": [...]} with one rating for every statement to FOLDER/output-round2.json and check that it is valid JSON. Report only that the file is written, without answers.

Address this before completing your current task.
```
