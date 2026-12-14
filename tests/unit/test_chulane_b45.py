import unittest

from scripts.analysis.chulane_b45 import COMMANDER, budget, index, scan, select


class TestCohort(unittest.TestCase):
    def setUp(self):
        self.deck = {
            "bracket": 4,
            "variante": "optimized",
            "urlhash": "u" * 22,
            "tags": ["Ramp"],
            "commanders": [COMMANDER],
            "cards": [
                {"name": COMMANDER, "quantity": 1},
                {"name": "Forest", "quantity": 98},
                {"name": "Timeless Witness", "quantity": 1},
            ],
        }
        self.cards = {}
        for i, name, layout in [
            ("c", COMMANDER, "normal"),
            ("f", "Forest", "normal"),
            ("w", "Timeless Witness", "normal"),
            ("t", "Timeless Witness", "token"),
        ]:
            self.cards[i] = {
                "oracle_id": i,
                "name": name,
                "layout": layout,
                "games": ["paper"],
                "color_identity": ["G"],
                "legalities": {"commander": "legal"},
                "type_line": "Basic Land" if i == "f" else "Creature",
            }
        self.lookup = index(self.cards, set())

    def test_identity(self):
        self.assertEqual(self.lookup["Timeless Witness"], "w")
        self.assertNotIn("Eternal Witness", self.lookup)
        self.cards["w"]["oracle_id"] = "t"
        with self.assertRaises(ValueError):
            index(self.cards, set())

    def test_scope(self):
        for source, b in [
            ("archidekt", 4),
            ("edhrec", 5),
            ("edhrec", 4.0),
            ("other", 4),
        ]:
            with self.assertRaises(ValueError):
                select(self.deck, source, b)
        self.assertIsNone(select(dict(self.deck, tags=["Land"]), "edhrec", 4))
        self.assertEqual(
            select(dict(self.deck, tags=["Landfall", "Combo"]), "edhrec", 4),
            "combo_review",
        )

    def test_dedup(self):
        out = scan(
            [self.deck, dict(self.deck, urlhash="v" * 22)],
            "edhrec",
            4,
            self.cards,
            set(),
        )
        self.assertEqual(out["counts"], {"raw": 2, "tag_candidate": 1, "duplicate": 1})
        self.assertEqual(out["hits"]["tag_candidate"], {"f": 1, "w": 1})

    def test_bad_ids(self):
        for bad in [None, "", " ", "x", False, [], "?" * 22, "a" * 21 + " "]:
            with self.assertRaises(ValueError):
                select(dict(self.deck, urlhash=bad), "edhrec", 4)
        missing = self.deck.copy()
        del missing["urlhash"]
        with self.assertRaises(ValueError):
            select(missing, "edhrec", 4)
        for bad in [True, None, 0, -1, "5"]:
            with self.assertRaises(ValueError):
                select({"id": bad, "name": "Ramp", "bracket": 4}, "archidekt", 4)

    def test_tag_conflict(self):
        for tags in [["Ramp", "Combo"], []]:
            second = dict(self.deck, urlhash="b" * 22, tags=tags)
            for batch in [[self.deck, second], [second, self.deck]]:
                out = scan(batch, "edhrec", 4, self.cards, set())
                self.assertEqual(out["counts"], {"raw": 2, "conflict_hold": 2})
                self.assertEqual(out["hits"], {})

    def test_id_conflict_component(self):
        b = dict(self.deck, urlhash="b" * 22)
        other = dict(b, cards=[self.deck["cards"][0], {"name": "Forest", "quantity": 99}])
        batch = [self.deck, b, other, dict(other, urlhash="d" * 22)]
        for order in [batch, batch[::-1]]:
            out = scan(order, "edhrec", 4, self.cards, set())
            self.assertEqual(out["counts"], {"raw": 4, "conflict_hold": 4})
            self.assertEqual(out["hits"], {})

    def test_price(self):
        self.assertEqual(budget(None), "unknown_ownership")
        self.assertEqual(budget({"ownership": "OWNED"}), "owned")
        self.assertEqual(budget({"ownership": "BUY", "native_status": "missing"}), "unknown_trend")
        self.assertEqual(
            budget(
                {
                    "ownership": "BUY",
                    "native_status": "at_or_below",
                    "display_eur": "5.00",
                }
            ),
            "buy_le_5",
        )
        with self.assertRaises(ValueError):
            budget(
                {
                    "ownership": "BUY",
                    "native_status": "at_or_below",
                    "display_eur": "5.01",
                }
            )


if __name__ == "__main__":
    unittest.main()
