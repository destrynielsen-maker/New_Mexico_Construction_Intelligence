from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import collect
from rio_rancho import COLUMNS, parse_report, read_monthly_report


INDEX = "https://www.rrnm.gov/2088/Construction-Start-Info"
REPORT = "https://www.rrnm.gov/DocumentCenter/View/90135/November-2026"


def monthly_workbook(total="2", second_date="2026-11-30"):
    sheet = ET.Element("worksheet")
    data = ET.SubElement(sheet, "sheetData")
    for number, values in {
        1: {"A": "CITY OF RIO RANCHO, NEW MEXICO"},
        2: {"A": "NOVEMBER 2026 SINGLE-FAMILY RESIDENTIAL STARTS"},
        3: {"A": "BY PERMIT ISSUE DATE"},
        5: {"P": "CONTRACTOR"},
        6: COLUMNS,
        7: {"B": "6816", "C": "PRESTON", "D": "RD", "E": "NE", "G": "26", "H": "10374",
            "I": "AP", "K": "210000", "L": "BLDG", "M": "46328", "N": "46329", "P": "Builder A"},
        8: {"G": "26", "H": "10311", "I": "PC", "L": "BLDG", "M": "2026-11-04", "N": second_date},
        9: {"B": total, "C": "SFR  TOTAL"},
    }.items():
        row = ET.SubElement(data, "row", {"r": str(number)})
        for key, value in values.items():
            cell = ET.SubElement(row, "c", {"r": f"{key}{number}", "t": "inlineStr"})
            ET.SubElement(ET.SubElement(cell, "is"), "t").text = value
    stream = BytesIO()
    with ZipFile(stream, "w") as workbook:
        workbook.writestr("xl/workbook.xml", '<workbook xmlns:r="urn:rels"><sheets>'
                          '<sheet name="SFRZA" r:id="rId1"/><sheet name="ADDITION" r:id="rId2"/>'
                          '</sheets></workbook>')
        workbook.writestr("xl/_rels/workbook.xml.rels", '<Relationships>'
                          '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                          '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/>'
                          '</Relationships>')
        workbook.writestr("xl/worksheets/sheet1.xml", ET.tostring(sheet))
        workbook.writestr("xl/worksheets/sheet2.xml", b"ignored fixture for other work")
    return stream.getvalue()


def fetch_public_fixture(url):
    if url == INDEX:
        payload = b'<a href="/DocumentCenter/View/90134/report.pdf">Current Monthly Construction Starts PDF</a>'
        payload += b'<a href="/DocumentCenter/View/90135/November-2026">Current Monthly <span>Construction Starts Excel</span></a>'
    elif url == REPORT:
        payload = monthly_workbook()
    else:
        raise AssertionError(f"unexpected public request: {url}")
    response = BytesIO(payload)
    response.geturl = lambda: url
    return response


class RioRanchoTests(unittest.TestCase):
    def test_official_report_links_and_issues_in_two_windows(self):
        start, end = date(2026, 11, 4), date(2026, 12, 5)
        records, covered_start, covered_end = read_monthly_report(INDEX, fetch_public_fixture, start, end)
        self.assertEqual((covered_start, covered_end), (start, date(2026, 11, 30)))
        self.assertEqual([source for _, source in records], [REPORT, REPORT])
        self.assertEqual([(row["permit_number"], row["issue_date"], row["source_status"]) for row, _ in records], [
            ("26-10374", "2026-11-03", "AP"), ("26-10311", "2026-11-30", "PC"),
        ])
        self.assertEqual(records[0][0]["address"], "6816 PRESTON RD NE")

    def test_out_of_month_dates_and_bad_subtotals_fail(self):
        with self.assertRaisesRegex(ValueError, "outside its report month"):
            parse_report(monthly_workbook(second_date="2026-12-01"))
        with self.assertRaisesRegex(ValueError, "subtotal did not reconcile"):
            parse_report(monthly_workbook(total="3"))

    def test_monthly_coverage_and_failed_refresh_retain_verified_issues(self):
        sources = collect.load_json(Path(collect.__file__).with_name("source.json"), {})["additional_sources"]
        source = next(config for config in sources if config["issuer"] == "Rio Rancho")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            data, public = root / "data", root / "public"
            as_of = date(2026, 12, 5)
            first = datetime(2026, 12, 5, 15, tzinfo=timezone.utc)
            second = datetime(2026, 12, 6, 15, tzinfo=timezone.utc)
            with patch("collect.request", side_effect=fetch_public_fixture):
                healthy = collect.run(source, data, public, as_of, acceptance=True, timestamp=first)
            json_path = public / "data" / "permits.json"
            displayed = collect.load_json(json_path, {})["permits"]
            self.assertEqual(healthy["coverage_start"], "2026-11-01")
            self.assertEqual(healthy["coverage_end"], "2026-11-30")
            self.assertEqual(healthy["latest_official_record_date"], "2026-11-30")
            self.assertEqual(healthy["collected_count"], 2)
            self.assertTrue(all(row["stage"] == "issued" for row in displayed))
            with patch("collect.request", side_effect=OSError("test timeout")):
                failed = collect.run(source, data, public, as_of, timestamp=second)
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(failed["last_successful_refresh"], healthy["last_successful_refresh"])
            self.assertEqual(failed["coverage_end"], "2026-11-30")
            self.assertEqual(collect.load_json(json_path, {})["permits"], displayed)
            rss = ET.parse(public / "feeds" / "single-family.xml")
            self.assertEqual({node.text for node in rss.findall("./channel/item/guid")},
                             {"NM:RIO RANCHO:26-10374", "NM:RIO RANCHO:26-10311"})
