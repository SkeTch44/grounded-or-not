# Grounded or not

A small checker that takes a reference document and an AI-generated answer, splits the answer into claims, and labels each claim supported, in-between, or unsupported. Every verdict shows the reference sentence it was judged against, so a human can check the checker.

Python 3, standard library only. No paid API, no installs.

## Run it

```
python3 grounded.py --demo
python3 grounded.py --reference examples/example1_reference.txt --answer examples/example1_answer.txt --omitted
python3 -m unittest discover -s tests
```

Add `--json` for machine-readable output. Add `--omitted` to also list reference sentences the answer does not seem to cover.

## How it works

1. The answer is split into claims: sentences first, then clauses split on ";" and "and".
2. For each claim, the reference sentence with the most topic-word overlap becomes the evidence. Numbers are excluded from this matching on purpose. If they were included, "idli costs 120 rupees" would match the sentence "Dosa costs 120 rupees" and pass. Matching on topic words picks the idli sentence, and then the number check catches the wrong price.
3. Hard checks run before the overlap score is trusted:
   - A number that appears nowhere in the reference makes the claim unsupported.
   - A number that exists in the document but not in the evidence sentence is treated as a possible swapped value (dosa 120, idli 60, claim says dosa is 60) and marked unsupported when the evidence match is strong. When the match is weaker, the claim may be combining two reference sentences, so it lands in in-between instead.
   - A negation mismatch ("parking is free" against "parking is not free") or a known antonym pair (open/closed, available/unavailable, and a few others) marks the claim unsupported, however high the word overlap is.
4. Otherwise the verdict comes from overlap: 60% or more of the claim's topic words in the evidence is supported, 35% or more is in-between, below that is unsupported.

Small normalisations help: number words up to twenty become digits ("four books" matches "4 books"), and a crude stemmer makes "opens" match "open" and "costs" match "cost".

## Examples

Three worked examples are in `examples/`, each a reference and answer pair.

Example 1 is a restaurant. The answer gets the opening time and dosa price right, swaps the idli price, drops a "not" from the parking line, and invents home delivery. Output: 2 supported, 3 unsupported, and `--omitted` flags the location sentence the answer never mentions.

Example 2 is a library. The answer says open on Sunday where the reference says closed, and gets the borrowing limit and membership price right. Output: 2 supported, 1 unsupported, reading room sentence omitted.

Example 3 is a train. One claim combines facts from two reference sentences and lands in in-between, one is supported, and one invents Wi-Fi. Output: 1 of each.

## Where it breaks

I tested the first version against cases designed to fool it, and it failed two of them: a swapped price and an open/closed flip both came back supported. The number and antonym checks above exist because of those failures. Cases it still gets wrong:

- Paraphrase. Reference: "The shop opens at 9 AM." Answer: "The store starts at nine in the morning." Verdict: unsupported, 0% overlap. The checker compares words, so synonyms are invisible to it. This is the biggest weakness.
- Facts spread across sentences. "The morning train takes 5 hours to Jaipur" is true given example 3's reference, but no single sentence covers it, so it lands in in-between.
- Inference. If the reference says a shop opens at 9 and closes at 10, "the shop is open at noon" is a fair conclusion, but the checker has no way to derive it.
- Claim splitting is naive. "Fish and chips cost 200 rupees" splits on "and", so the checker only judges "chips cost 200 rupees". It happens to give the right verdict there, but the claim it judged is not the claim that was made.
- Negation scope. "Not only dosa but also idli is available" would trip the negation check even though nothing is being denied.
- Numbers written as words only work up to twenty. "One hundred rupees" will not match "100 rupees". Dates and times in different formats (9 AM vs 09:00) also do not match.
- The omitted-facts list uses the same word overlap, so a paraphrased fact can show up as omitted even when the answer covers it.

The thresholds (60% and 35%) are chosen by feel from the examples, not calibrated on labelled data. On real answers they would need tuning, and the in-between band is where most of the mistakes would sit.

## Alternatives I considered

- **TF-IDF / BM25.** A cheap upgrade to word matching: rare words count more than common ones, so evidence retrieval gets slightly better. It still compares words, so paraphrase still fails. Worth adding before anything heavier, not instead of it.
- **Embedding similarity alone.** Handles paraphrase, but similarity means "same topic", not "same truth": "parking is free" and "parking is not free" sit very close together in vector space. Embeddings are good at finding the evidence sentence and bad at judging it, so I would not let them decide the verdict.
- **An NLI model.** Entailment / neutral / contradiction maps almost exactly onto supported / in-between / unsupported, and a small model is cheap and fast to run per claim. The cost is a model dependency and verdicts that are harder to explain than a word count.
- **An LLM judge.** The most flexible option, especially if it must quote the exact evidence line and that quote is verified in code before the verdict is trusted. It is also the slowest and most expensive per claim, and the judge itself can hallucinate, which is the failure this checker exists to catch.
- **A hosted evaluation / guardrails service.** Fastest to ship and someone else maintains the models, but it adds per-call cost, network latency, and a dependency I cannot inspect when a verdict looks wrong. For a one-hour, no-paid-API exercise it also hides exactly the judgment being tested, so building the transparent baseline was the right call here.

## What I would do next

Replace word overlap with embedding similarity to find the evidence sentence, then judge the claim against that sentence with an NLI model or an LLM judge that has to quote its evidence. Keep the number check as a hard rule on top, since models are exactly the thing that swaps prices. Route by confidence to control cost and latency: the cheap checks settle clear claims, and only in-between claims go to the expensive judge or a human. Before trusting any of it, build a small labelled set of reference/answer pairs, including paraphrases, contradictions, swapped numbers, and invented facts, and measure where each version fails: how many unsupported claims it catches, and how many supported ones it wrongly flags. The current checker would be the baseline that set is measured against, and the thresholds would be tuned on that data instead of chosen by feel.

## How I used a coding agent

I used Muse (Orion) as a coding agent to draft the code, examples, and tests. The design changed after testing that draft against trap cases: the swapped-price and open/closed failures above came from running the draft, and the fixes came from working out why it failed. I reviewed the final code and can explain each check. The dashboard step mentions OpenAI Codex; I do not use Codex, I used Muse, so I am stating that here instead of claiming otherwise.
