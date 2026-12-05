import csv
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import collect


class AlbuquerqueScopeTests(unittest.TestCase):
    def test_requires_city_issuance_and_explicit_new_single_family_scope(self):
        root = Path(__file__).resolve().parent.parent
        config = collect.load_json(root / "source.json", {})["additional_sources"][0]
        new_home = {
            "ApplicationPermitNumber": "BPR-2026-01052",
            "IssueDate": "20261202",
            "TypeofWork": "Building Residential",
            "Description": (
                "(Building Residential) Residential - New Construction (Issued)  : "
                "New single family dwelling - detached"
            ),
            "Status": "Issued",
            "NumberOfUnits": "1",
        }

        stream = StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=collect.configured_fields(config))
        writer.writeheader()
        writer.writerows([
            new_home,
            new_home,
            {**new_home, "ApplicationPermitNumber": "BPR-2026-01059",
             "Description": new_home["Description"].split(":")[0] + ": Proposed Tuff Shed"},
            {**new_home, "ApplicationPermitNumber": "BPR-2026-00997",
             "Description": new_home["Description"] + " REISSUE of a previous permit"},
            {**new_home, "ApplicationPermitNumber": "undated", "IssueDate": ""},
            {**new_home, "ApplicationPermitNumber": "review", "Status": "In Review"},
            {**new_home, "ApplicationPermitNumber": "trade", "TypeofWork": "Solar"},
            {**new_home, "ApplicationPermitNumber": "addition",
             "Description": new_home["Description"].replace("New Construction", "Addition")},
        ])
        with patch("collect.request", return_value=BytesIO(stream.getvalue().encode("utf-8"))):
            start, end = date(2026, 11, 21), date(2026, 12, 5)
            records = collect.pull(config, start, end, collect.source_timezone(config))
            collect.check_controls(config, records, start, end)

        self.assertEqual(set(records), {"NM:ALBUQUERQUE:BPR-2026-01052"})
        permit = records["NM:ALBUQUERQUE:BPR-2026-01052"]
        self.assertEqual(permit["issue_date"], "2026-12-02")
        self.assertEqual(permit["classification"], "SINGLE_FAMILY")
        self.assertEqual(permit["units"], 1)
        self.assertEqual(permit["source_status"], "Issued")
