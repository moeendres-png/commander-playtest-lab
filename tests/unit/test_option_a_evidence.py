import unittest

from scripts.analysis.option_a_evidence import CHU, COMMANDER, count


def card(name, quantity=1, *cats):
    return {"name": name, "quantity": quantity, "categories": list(cats), "companion": False}


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.deck = {
            "bracket": 3,
            "cards": [
                card(COMMANDER, 1, "Commander"),
                card("Forest", 97),
                card(CHU[2]),
                card(CHU[3]),
                card(CHU[1], 1, "Maybeboard"),
                card(CHU[0], 1, "Sideboard"),
            ],
            "_deleted_entries": 0,
            "_name_missing": 0,
        }

    def test_exact_name_local_duplicates_and_exclusions(self):
        second = dict(self.deck, cards=self.deck["cards"][::-1])
        bad = dict(self.deck, _deleted_entries=1)
        short = dict(self.deck, cards=self.deck["cards"][:3])
        self.assertEqual(
            count([self.deck, second, bad, short], "archidekt", 3),
            ["archidekt", 3, 4, 2, 1, 1, 0, 0, 1, 1, 1],
        )

    def test_reject_unknown_empty_wrong_scope_and_boolean(self):
        for changed in (
            {"bracket": 4},
            {"bracket": 3.0},
            {"_name_missing": 1},
            {"cards": [card("Forest", 100)]},
            {"cards": [card(COMMANDER, 1, "Commander"), card("Forest", True)]},
        ):
            with self.assertRaises(ValueError):
                count([dict(self.deck, **changed)], "archidekt", 3)
        with self.assertRaises(ValueError):
            count([], "archidekt", 3)

    def test_no_cross_source_count(self):
        d = dict(self.deck, commanders=[COMMANDER], cards=self.deck["cards"][:4])
        self.assertEqual(count([d], "edhrec", 3), ["edhrec", 3, 1, 0, 0, 1, 0, 0, 1, 1, 1])
        with self.assertRaises(ValueError):
            count([dict(d, commanders=["Another"])], "edhrec", 3)

    def test_commander_precedes_board_but_not_companion(self):
        for label in ("Sideboard", "Maybeboard"):
            extra = card("Alternative", 1, "Commander", label)
            other = dict(self.deck, cards=[*self.deck["cards"], extra])
            self.assertEqual(count([self.deck, other], "archidekt", 3)[2:6], [2, 1, 0, 1])
            extra["companion"] = True
            self.assertEqual(count([self.deck, other], "archidekt", 3)[2:6], [2, 0, 1, 1])
