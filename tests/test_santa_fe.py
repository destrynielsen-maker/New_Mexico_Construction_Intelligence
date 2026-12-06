from datetime import date
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

import collect
import santa_fe


NOV_18 = date(2026, 11, 18)
NOV_30 = date(2026, 11, 30)
CRITERIA = {"PermitCriteria": {"IssueDateFrom": None, "IssueDateTo": None}}


def permit(index, **changes):
    module, kind, workclass, status = santa_fe.ISSUED_SINGLE_FAMILY
    return {
        "CaseId": str(UUID(int=index)), "CaseNumber": f"2026-{index:05d}-BLDR",
        "IssueDate": "2026-11-18T00:00:00", "ModuleName": module,
        "CaseType": kind, "CaseWorkclass": workclass, "CaseStatus": status,
        "AddressDisplay": None, "ProjectName": "", "Description": "", **changes,
    }


class SantaFeTests(unittest.TestCase):
    def test_pages_complete_with_exact_class_and_issued_state(self):
        qualifying = permit(1)
        cases = [
            qualifying,
            permit(2, CaseStatus="Held"),
            permit(3, CaseStatus="In Review"),
            permit(4, CaseStatus="Complete"),
            permit(5, CaseType="Alterations with Exterior Changes to Single Family Detached Dwelling"),
            permit(6, CaseWorkclass="Addition"),
            permit(7, ModuleName=3),
            *(permit(index, CaseStatus="Held") for index in range(8, 28)),
        ]
        guest = Mock(side_effect=[
            CRITERIA,
            {"TotalFound": 27, "TotalPages": 2, "EntityResults": cases[:25]},
            {"TotalFound": 27, "TotalPages": 2, "EntityResults": cases[25:]},
        ])
        accepted = santa_fe.collect_windows(guest, NOV_18, NOV_18)
        self.assertEqual(accepted, [(qualifying, f"{santa_fe.PORTAL}#/permit/{qualifying['CaseId']}")])
        pages = [call.args[1]["PermitCriteria"] for call in guest.call_args_list[1:]]
        self.assertEqual([page["PageNumber"] for page in pages], [1, 2])
        self.assertEqual(pages[0]["IssueDateFrom"], "2026-11-18T07:00:00.000Z")
        self.assertEqual(pages[0]["IssueDateTo"], "2026-11-18T07:00:00.000Z")
        self.assertEqual(santa_fe.civil_midnight(date(2026, 7, 1)), "2026-07-01T06:00:00.000Z")

    def test_result_rejects_paging_changes_duplicates_and_outside_dates(self):
        first = [permit(index) for index in range(1, 26)]
        first_page = {"TotalFound": 26, "TotalPages": 2, "EntityResults": first}
        for second_page, message in (
            ({"TotalFound": 25, "TotalPages": 1, "EntityResults": []}, "pagination"),
            ({"TotalFound": 26, "TotalPages": 2, "EntityResults": [first[0]]}, "reconcile"),
            ({"TotalFound": 26, "TotalPages": 2, "EntityResults": [
                permit(26, IssueDate="2026-11-19T00:00:00"),
            ]}, "reconcile"),
        ):
            guest = Mock(side_effect=[CRITERIA, first_page, second_page])
            with self.subTest(second_page=second_page):
                with self.assertRaisesRegex(RuntimeError, message):
                    santa_fe.collect_windows(guest, NOV_18, NOV_18)

    def test_browser_denial_is_not_retried(self):
        driver = Mock(return_value={"status": 403, "data": None})
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            santa_fe.browser_search(driver, "criteria")
        driver.assert_called_once()

    @patch("collect.read_santa_fe")
    def test_config_preserves_public_city_card_and_issued_date(self, read):
        config = collect.load_json(Path("source.json"), {})
        source = next(row for row in config["additional_sources"] if row["issuer"] == "Santa Fe")
        card = f"{santa_fe.PORTAL}#/permit/99572496-666f-417e-be5b-d1d2025194f9"
        read.return_value = [(permit(
            52944, CaseNumber="2026-52944-BLDR", IssueDate="2026-11-30T00:00:00",
            CaseId="99572496-666f-417e-be5b-d1d2025194f9",
        ), card)]
        result = collect.pull(source, NOV_18, NOV_30, collect.source_timezone(source))
        row = result["NM:SANTA FE:2026-52944-BLDR"]
        self.assertEqual(row["issue_date"], "2026-11-30")
        self.assertEqual(row["record_kind"], "building_permit")
        self.assertEqual(row["stage"], "issued")
        self.assertEqual(row["classification"], "SINGLE_FAMILY")
        self.assertEqual(row["source_url"], card)
        self.assertIsNone(row["contractor"])
        collect.check_controls(source, result, NOV_18, NOV_30)
