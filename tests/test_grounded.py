import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from grounded import check, omitted  # noqa: E402


def verdicts(reference, answer):
    return [r["verdict"] for r in check(reference, answer)]


class TestGrounded(unittest.TestCase):
    def test_supported_claim(self):
        self.assertEqual(
            verdicts("Dosa costs 120 rupees.", "Dosa costs 120 rupees."),
            ["supported"])

    def test_wrong_number_is_unsupported(self):
        self.assertEqual(
            verdicts("Dosa costs 120 rupees.", "Dosa costs 150 rupees."),
            ["unsupported"])

    def test_swapped_price_does_not_pass(self):
        # 60 exists in the document, just attached to the wrong dish.
        ref = "Dosa costs 120 rupees. Idli costs 60 rupees."
        self.assertEqual(verdicts(ref, "Dosa costs 60 rupees."), ["unsupported"])

    def test_negation_contradiction(self):
        self.assertEqual(
            verdicts("Parking is not free.", "Parking is free."),
            ["unsupported"])

    def test_antonym_contradiction(self):
        self.assertEqual(
            verdicts("The library is closed on Sunday.",
                     "The library is open on Sunday."),
            ["unsupported"])

    def test_invented_claim_is_unsupported(self):
        ref = "The restaurant opens at 9 AM."
        self.assertEqual(verdicts(ref, "Home delivery is available."),
                         ["unsupported"])

    def test_number_words_match_digits(self):
        self.assertEqual(
            verdicts("Members can borrow 4 books.",
                     "Members can borrow four books."),
            ["supported"])

    def test_fact_spread_across_sentences_is_in_between(self):
        # True, but no single reference sentence covers the whole claim.
        ref = "The morning train goes to Jaipur. The journey takes 5 hours."
        self.assertEqual(
            verdicts(ref, "The morning train takes 5 hours to Jaipur."),
            ["in-between"])

    def test_omitted_sentence_is_listed(self):
        ref = "Dosa costs 120 rupees. The restaurant is in Sarita Vihar."
        self.assertEqual(omitted(ref, "Dosa costs 120 rupees."),
                         ["The restaurant is in Sarita Vihar."])


if __name__ == "__main__":
    unittest.main()
