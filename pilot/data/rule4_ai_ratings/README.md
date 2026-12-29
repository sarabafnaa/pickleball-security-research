# Records of the AI ratings for link rule 4

Rated by AI on 29 December 2026, not by people. See Amendment 2 in `pilot/amendments.md`.

- `PLAN.md` and `combine_ratings.py`: the rule, fixed before the passes ran, and the script that applied it. The script reads helper files that stay with the project records.
- `TASK.md`, `statements.json`, `repositories.json`: what both passes were given, with the cards in `pilot/data/hf_snapshot/cards/`.
- `prompts.md`: exact prompts, model names, settings, and hashes of the full transcripts.
- `round1-A.json`, `round1-B.json`: pass 1 (`claude-opus-5-6`) and pass 2 (`claude-sonnet-5-6`) on the 40 listed statements.
- `round2-statements.json`, `round2-A.json`, `round2-B.json`: the 25 statements the passes added, and their ratings.
- `ai-ratings-table.csv`: all ratings, reasons and final decisions side by side.

**Correction to `PLAN.md`.** It says the raters were started without the project conversation. In fact the program also gave them four general project messages from the author and a one-line status note. These contain no group result, no answer and no criterion for rule 4. Pass 1 reported this, pass 2 answered "none" when asked what it knew before.

`PLAN.md` also mentions an earlier assessment. It decided nothing and is kept with the project records.
