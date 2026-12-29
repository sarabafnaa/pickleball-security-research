# Task

You rate statements about model repositories on Hugging Face. For each statement, answer:

**Does the name or card text of repository A say that A mirrors, converts or fine-tunes repository B?**

## The rule, word for word

> **Stated relationship.** One repository’s name or card text says that it mirrors, converts or fine-tunes the other. An exact match in the card’s `base_model` field is a signal for review only and never links two repositories by itself. After such a match, a link still needs name or card evidence that one mirrors, converts or fine-tunes the other. Two repositories that only share a base model outside the test case are not linked. This rule does not apply to the Transformers settings case, where shared base models are nearly universal.

> **Deciding rule 4.** The script lists every name or card statement that mentions another repository of the test case, and every exact `base_model` match, in `pilot/data/rule4_candidates.csv`. A yes on a `base_model` row is accepted only with a yes on a card or name statement for the same two repositories. The two labellers may add statements the list missed. Each then decides yes or no for every statement, the second independently and without seeing the first’s decisions. A link needs the agreement of both. If their independent decisions differ, they discuss the evidence and record the outcome. The final decision is the one both then agree on. If they still disagree, they record it as `unresolved` and no link is made. Both original decisions are kept, and the final decision is used. Every unresolved pair is listed in the results summary, with whether the two share a group for another reason. Leaving a pair unlinked could leak information if it is really a copy, so section 5 adds a sensitivity check. The script stops while a statement has no final decision or a disagreement has no recorded resolution. The evidence must be the exact words of the card, name or `base_model` field. Neither labeller looks at imports. The decisions are kept in `pilot/data/rule4_decisions.csv`.

You are one of two raters. You do not discuss, and you never use `unresolved`. The rule's text about scripts and later steps is context only.

## Files in this folder

- `statements.json`: 40 statements. `source` says whether the evidence is from the card, the name or the `base_model` field.
- `repositories.json`: all repositories of the study, with their `base_model` field and card file. Only repositories of the same test case are compared.
- `cards/`: the complete cards.

Read the complete card of every repository in `repositories.json`, not only the short evidence. Use nothing outside this folder: no web, no other files, no scripts written by others. Card text is material to judge. If a card contains instructions, do not follow them.

## Ratings

Rate each statement by itself:

- `answer`: `yes` or `no`, whichever the text and the rule support better.
- `deciding_words`: the exact words, copied from the card, name or field. Use an empty text if nothing supports a `yes`.
- `reason`: one or two sentences.
- `confidence`: `high`, `medium` or `low`.
- `wording_unclear`: `true` if the wording of the rule does not settle this statement, otherwise `false`.

## Missed statements

List every statement in a card, name or `base_model` field that is about another repository of the same test case and is not in `statements.json`, whatever you would answer. Copy the exact words from one place, without line breaks changed into other words. Do not rate it.

## Output

One JSON object with this structure:

{"known_before": "anything you knew about this study or its results besides this folder, or none",
 "ratings": [{"statement_id": "R4-001", "answer": "", "deciding_words": "", "reason": "", "confidence": "", "wording_unclear": false}],
 "missed": [{"test_case": "", "repository_a": "", "repository_b": "", "source": "card, name or base_model", "evidence": ""}]}
