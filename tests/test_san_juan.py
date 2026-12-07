from datetime import date
import unittest
from unittest.mock import patch

from san_juan import CASE_TYPE, NEXT, read_cards, verified_record


class SanJuanPermitTests(unittest.TestCase):
    def test_scope_identity_and_issue_date_must_agree(self):
        card = {"number": "26-11-002-NEWR", "issue": "11/10/2026"}
        detail = {
            "number": card["number"], "issued": "11/10/2026", "countyType": True,
            "address": "6 ROAD 3063, AZTEC, NM 87410", "status": "Issued",
        }
        window = date(2026, 11, 1), date(2026, 11, 30)
        record = verified_record(card, detail, *window)
        self.assertEqual(record["permit_type"], CASE_TYPE)
        self.assertEqual(record["issue"], "2026-11-10")
        for change in (
            {"countyType": False}, {"issued": ""}, {"number": "26-11-001-NEWR"},
            {"issued": "11/09/2026"}, {"issued": "12/10/2026"},
        ):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                verified_record(card, {**detail, **change}, *window)

    @patch("san_juan.result_page")
    @patch("san_juan.execute", return_value=True)
    def test_pagination_reconciles_total_and_identifiers(self, execute, result_page):
        first = {"number": "26-11-002-NEWR", "guid": "5d2ade3d-7742-49ec-880c-b4f901164601"}
        second = {"number": "26-11-001-NEWR", "guid": "f96cc939-16fd-4f0a-8f2c-b4f901099608"}
        window = date(2026, 11, 1), date(2026, 11, 30)
        driver = lambda *args: None
        result_page.side_effect = [(2, [first]), (2, [second])]
        self.assertEqual(read_cards(driver, *window), [first, second])
        execute.assert_any_call(driver, NEXT, 1)

        result_page.side_effect = [(2, [first]), (2, [first])]
        with self.assertRaisesRegex(RuntimeError, "identities did not reconcile"):
            read_cards(driver, *window)


if __name__ == "__main__":
    unittest.main()
