"""Read Rio Rancho's public monthly issued single-family building permit workbook."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from io import BytesIO
from pathlib import PurePosixPath
import re
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


REPORT_LABEL = "current monthly construction starts excel"
HOSTS = {"rrnm.gov", "www.rrnm.gov"}
MAX_DOWNLOAD = 2_000_000
MAX_XML = 4_000_000
SHEET_NAME = "SFRZA"
COLUMNS = {
    "B": "Street No.", "C": "Street Name", "D": "Suffix", "E": "Quadrant",
    "G": "Permit Year", "H": "Permit Number", "I": "Status", "K": "VALUATION",
    "L": "Permit Type", "N": "Issue Date MM/DD/YYYY",
}


def clean(value):
    return " ".join(value.split())


class ReportLink(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = None
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            link = dict(attrs).get("href")
            self.active = (link, []) if link else None

    def handle_data(self, data):
        if self.active:
            self.active[1].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.active:
            link, words = self.active
            if clean("".join(words)).casefold() == REPORT_LABEL:
                self.links.add(link)
            self.active = None


def official_url(url, workbook=False):
    location = urlsplit(url)
    if (
        location.scheme != "https" or location.netloc.lower() not in HOSTS
        or workbook and not re.match(r"^/DocumentCenter/View/[0-9]+(?:/|$)", location.path, re.I)
    ):
        raise ValueError("Rio Rancho source link uses an unexpected location")
    return url


def download(fetch, url, workbook=False):
    with fetch(official_url(url, workbook)) as response:
        official_url(response.geturl(), workbook)
        payload = response.read(MAX_DOWNLOAD + 1)
    if len(payload) > MAX_DOWNLOAD:
        raise ValueError("Rio Rancho public source exceeds its size limit")
    return payload


def xml_member(workbook, name):
    if workbook.getinfo(name).file_size > MAX_XML:
        raise ValueError(f"Rio Rancho workbook part exceeds its size limit: {name}")
    return ET.fromstring(workbook.read(name))


def worksheet(workbook):
    metadata = xml_member(workbook, "xl/workbook.xml")
    matches = [item for item in metadata.findall(".//{*}sheet") if item.get("name") == SHEET_NAME]
    if len(matches) != 1:
        raise ValueError("Rio Rancho single-family starts worksheet was not found exactly once")
    sheet_id = next(value for key, value in matches[0].attrib.items() if key.endswith("}id"))
    relations = xml_member(workbook, "xl/_rels/workbook.xml.rels")
    target = next(item.get("Target", "") for item in relations if item.get("Id") == sheet_id)
    path = PurePosixPath(target.lstrip("/")) if target.startswith("/") else PurePosixPath("xl", target)
    if not re.fullmatch(r"xl/worksheets/[^/]+\.xml", path.as_posix()):
        raise ValueError("Rio Rancho single-family starts worksheet path is invalid")
    shared_strings = []
    if "xl/sharedStrings.xml" in workbook.namelist():
        shared_strings = [
            "".join(text.text or "" for text in item.iterfind(".//{*}t"))
            for item in xml_member(workbook, "xl/sharedStrings.xml")
        ]
    epoch_settings = metadata.find("{*}workbookPr")
    uses_1904_epoch = epoch_settings is not None and epoch_settings.get("date1904") in ("1", "true")
    epoch = date(1904, 1, 1) if uses_1904_epoch else date(1899, 12, 30)
    return xml_member(workbook, path.as_posix()), shared_strings, epoch


def cell_value(cell, shared_strings):
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(text.text or "" for text in cell.iterfind(".//{*}t"))
    value = cell.findtext("{*}v", "")
    if kind == "s" and value:
        return shared_strings[int(value)]
    return value


def sheet_rows(sheet, shared_strings):
    for row in sheet.iterfind(".//{*}row"):
        number = row.get("r", "")
        if not number.isdigit():
            raise ValueError("Rio Rancho worksheet row has no numeric index")
        yield int(number), {
            re.sub(r"[0-9]+$", "", cell.get("r", "")): cell_value(cell, shared_strings).strip()
            for cell in row.iterfind("{*}c")
        }


def issue_date(value, epoch):
    if re.fullmatch(r"[0-9]{1,6}(?:\.0+)?", value):
        return epoch + timedelta(days=int(Decimal(value)))
    if "/" in value:
        return datetime.strptime(value, "%m/%d/%Y").date()
    return date.fromisoformat(value)


def parse_report(payload):
    try:
        with ZipFile(BytesIO(payload)) as workbook:
            sheet, shared_strings, epoch = worksheet(workbook)
        rows = dict(sheet_rows(sheet, shared_strings))
    except (BadZipFile, ET.ParseError, IndexError, StopIteration) as failure:
        raise ValueError("Rio Rancho single-family permit workbook structure is invalid") from failure
    title = clean(rows.get(2, {}).get("A", ""))
    match = re.fullmatch(r"([A-Z]+ [0-9]{4}) SINGLE-FAMILY RESIDENTIAL STARTS", title, re.I)
    if (
        clean(rows.get(1, {}).get("A", "")).upper() != "CITY OF RIO RANCHO, NEW MEXICO"
        or clean(rows.get(3, {}).get("A", "")).upper() != "BY PERMIT ISSUE DATE"
        or not match
        or clean(rows.get(5, {}).get("P", "")).upper() != "CONTRACTOR"
        or any(clean(rows.get(6, {}).get(key, "")).casefold() != value.casefold()
               for key, value in COLUMNS.items())
    ):
        raise ValueError("Rio Rancho workbook issuer, issue-date or single-family headers changed")
    month = datetime.strptime(match[1], "%B %Y").date()
    month_end = month.replace(day=monthrange(month.year, month.month)[1])
    records = []
    totals = []
    for number, row in rows.items():
        if number <= 6:
            continue
        if clean(row.get("C", "")).upper() == "SFR TOTAL":
            totals.append(row.get("B"))
            continue
        year, serial = row.get("G", ""), row.get("H", "")
        if not year and not serial:
            continue
        if not re.fullmatch(r"[0-9]{2}", year) or not re.fullmatch(r"[0-9]+", serial):
            raise ValueError("Rio Rancho single-family permit identifier is incomplete")
        if row.get("L") != "BLDG" or not row.get("N"):
            raise ValueError("Rio Rancho single-family row lacks an issued BLDG permit")
        issued = issue_date(row["N"], epoch)
        if not month <= issued <= month_end:
            raise ValueError("Rio Rancho single-family issue date is outside its report month")
        records.append({
            "permit_number": f"{year}-{serial}", "issue_date": issued.isoformat(),
            "address": clean(" ".join(row.get(key, "") for key in "BCDE")),
            "permit_type": row["L"], "source_status": row.get("I", ""),
            "contractor": row.get("P", ""), "valuation": row.get("K", ""),
        })
    try:
        subtotal = Decimal(totals[0]) if len(totals) == 1 else None
    except (InvalidOperation, TypeError) as failure:
        raise ValueError("Rio Rancho single-family subtotal is invalid") from failure
    if subtotal != len(records) or len({record["permit_number"] for record in records}) != len(records):
        raise ValueError("Rio Rancho single-family report subtotal did not reconcile to unique permits")
    return records, month, month_end


def read_monthly_report(index_url, fetch, start, end):
    parser = ReportLink()
    parser.feed(download(fetch, index_url).decode("utf-8-sig"))
    parser.close()
    if len(parser.links) != 1:
        raise ValueError("Rio Rancho current monthly Excel link was not found exactly once")
    link = urljoin(index_url, parser.links.pop())
    records, month, month_end = parse_report(download(fetch, link, workbook=True))
    coverage_start = max(start, month)
    coverage_end = min(end, month_end)
    if coverage_start > coverage_end:
        raise ValueError("Rio Rancho current reports do not cover the requested collection window")
    return [(row, link) for row in records], coverage_start, coverage_end
