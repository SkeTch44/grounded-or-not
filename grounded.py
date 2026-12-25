#!/usr/bin/env python3
"""Grounded or not: check each claim in an AI answer against a reference doc.

No paid API, standard library only.

How it works:
1. Split the answer into claims (sentences, then clauses split on ";" / "and").
2. For each claim, find the reference sentence with the most word overlap.
3. Apply hard checks before trusting the overlap score:
   - a number that appears nowhere in the reference makes the claim
     unsupported. A number that exists in the document but not in the
     evidence sentence is the swapped-price case (dosa 120, idli 60,
     claim says "dosa costs 60"): unsupported when the evidence match is
     strong, in-between when the claim may be combining two sentences.
     Evidence is picked by topic words first, numbers excluded, so
     "idli costs 120" matches the idli sentence and then fails the
     number check, instead of matching the dosa sentence and passing;
   - a negation mismatch ("parking is free" vs "parking is not free") or
     a known antonym ("open" vs "closed") means the claim contradicts
     the evidence, however high the overlap is.
4. Verdict per claim: supported / in-between / unsupported, with the
   evidence sentence shown so a human can check the checker.

Word overlap cannot understand paraphrase or inference. The README lists
where this breaks, with examples.
"""
import argparse
import json
import re
import sys

STOP = set("""a an the is are was were be been being to of in on at for with and or
but if then than that this it its as by from has have had do does did will would
can could should may might must shall i you he she we they them his her their our
your my me him us not no yes so such into over under about there here also just
very more most other some any each per via""".split())

NEG = {"not", "no", "never", "without", "cannot", "cant", "doesnt", "dont",
       "isnt", "arent", "wont", "nor", "neither"}

# Small, deliberate list. A bigger list starts guessing.
ANTONYMS = [("open", "closed"), ("available", "unavailable"),
            ("allowed", "prohibited"), ("included", "excluded"),
            ("free", "paid"), ("present", "absent"),
            ("required", "optional")]

NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def words(text):
    """Lowercase word tokens; number words become digits (nine -> 9)."""
    text = text.lower().replace("'", "").replace(",", "")
    return [NUMBER_WORDS.get(w, w) for w in re.findall(r"[^\W_]+(?:\.\d+)?", text)]


def stem(word):
    """Crude stemming so opens/open and costs/cost match. Nothing more."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def content(text):
    return [stem(w) for w in words(text) if w not in STOP]


def numbers(text):
    """Numbers as normalised strings: 120.0 and 120 and 'one hundred' aside,
    120.0 == 120. Number words up to twenty are handled in words()."""
    out = []
    for w in words(text):
        if re.fullmatch(r"\d+(?:\.\d+)?", w):
            out.append(str(int(float(w))) if float(w).is_integer() else w)
    return out


def split_claims(answer):
    claims = []
    for part in re.split(r"(?<=[.!?])\s+", answer.strip()):
        for clause in re.split(r"\s*;\s*|\s+and\s+", part):
            clause = clause.strip(" .!?")
            if len(content(clause)) >= 2:
                claims.append(clause)
    return claims


def split_reference(reference):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", reference.strip())
            if s.strip()]


def contradiction(claim, evidence):
    """Return a reason string if the claim flips the evidence, else None."""
    cw, ew = set(words(claim)), set(words(evidence))
    if bool(cw & NEG) != bool(ew & NEG):
        return "negation mismatch with evidence"
    for a, b in ANTONYMS:
        if (a in cw and b in ew and b not in cw) or (b in cw and a in ew and a not in cw):
            return f"contradicts evidence ({a} vs {b})"
    return None


def check(reference, answer):
    """Return one dict per claim: claim, verdict, score, reason, evidence."""
    ref_sents = split_reference(reference)
    ref_numbers = set(numbers(reference))
    results = []
    for claim in split_claims(answer):
        # Match evidence on topic words only. Including numbers would let
        # "idli costs 120" match the dosa sentence (which has the 120).
        topic = {w for w in content(claim) if not re.fullmatch(r"\d+(?:\.\d+)?", w)}
        best, best_overlap = "", 0.0
        for sent in ref_sents:
            overlap = len(topic & set(content(sent))) / len(topic) if topic else 0.0
            if overlap > best_overlap:
                best, best_overlap = sent, overlap
        claim_numbers = numbers(claim)
        missing_doc = [n for n in claim_numbers if n not in ref_numbers]
        missing_evidence = [n for n in claim_numbers if n not in numbers(best)]
        contra = contradiction(claim, best) if best else None
        if contra and best_overlap >= 0.5:
            verdict, reason = "unsupported", contra
        elif missing_doc:
            verdict = "unsupported"
            reason = f"number(s) {', '.join(missing_doc)} not in reference"
        elif missing_evidence and best_overlap > 0.6:
            verdict = "unsupported"
            reason = (f"number(s) {', '.join(missing_evidence)} not in evidence "
                      "sentence, possible swapped value")
        elif best_overlap >= 0.6 and not missing_evidence:
            verdict, reason = "supported", f"{best_overlap:.0%} of claim words in evidence"
        elif best_overlap >= 0.35:
            verdict = "in-between"
            reason = f"only partial overlap ({best_overlap:.0%})"
            if missing_evidence:
                reason += "; number found elsewhere in reference, not in evidence"
        else:
            verdict, reason = "unsupported", f"only {best_overlap:.0%} overlap with reference"
        results.append({"claim": claim, "verdict": verdict,
                        "score": round(best_overlap, 2),
                        "reason": reason, "evidence": best})
    return results


def omitted(reference, answer):
    """Reference sentences the answer barely touches. Rough: a paraphrased
    fact can show up here even though the answer covers it."""
    answer_words = set(content(answer))
    out = []
    for sent in split_reference(reference):
        sw = set(content(sent))
        if sw and len(sw & answer_words) / len(sw) < 0.35:
            out.append(sent)
    return out


DEMO_REFERENCE = ("The restaurant opens at 9 AM. Dosa costs 120 rupees. "
                  "Idli costs 60 rupees. Parking is not free.")
DEMO_ANSWER = ("It opens at 9 AM and dosa costs 120 rupees. "
               "Idli costs 120 rupees. Parking is free. Home delivery is available.")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Check AI answer claims against a reference document.")
    ap.add_argument("--reference", help="reference text file")
    ap.add_argument("--answer", help="AI answer text file")
    ap.add_argument("--demo", action="store_true", help="run the built-in example")
    ap.add_argument("--json", action="store_true", help="output JSON")
    ap.add_argument("--omitted", action="store_true",
                    help="also list reference sentences the answer does not cover")
    args = ap.parse_args(argv)

    if args.demo:
        reference, answer = DEMO_REFERENCE, DEMO_ANSWER
    elif args.reference and args.answer:
        try:
            with open(args.reference, encoding="utf-8") as f:
                reference = f.read()
            with open(args.answer, encoding="utf-8") as f:
                answer = f.read()
        except OSError as e:
            ap.error(str(e))
    else:
        ap.error("give --demo or both --reference and --answer")
    if not reference.strip() or not answer.strip():
        ap.error("reference and answer must both be non-empty")

    results = check(reference, answer)
    if args.json:
        payload = {"claims": results}
        if args.omitted:
            payload["omitted"] = omitted(reference, answer)
        print(json.dumps(payload, indent=2))
        return 0

    marks = {"supported": "OK ", "in-between": "?  ", "unsupported": "BAD"}
    for r in results:
        print(f"[{marks[r['verdict']]}] {r['claim']}")
        print(f"       {r['verdict']}: {r['reason']}")
        print(f"       evidence: {r['evidence'] or 'none found'}")
    counts = {v: sum(1 for r in results if r["verdict"] == v)
              for v in ("supported", "in-between", "unsupported")}
    print(f"\n{counts['supported']} supported, {counts['in-between']} in-between, "
          f"{counts['unsupported']} unsupported, out of {len(results)} claims")
    if args.omitted:
        missing = omitted(reference, answer)
        print("\nReference sentences the answer does not seem to cover:")
        for sent in missing or ["(none)"]:
            print(f"  - {sent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
