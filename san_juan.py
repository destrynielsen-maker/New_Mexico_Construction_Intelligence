"""Collect San Juan County's exact residential-new permits from public SmartGov."""

from datetime import date, datetime
import re
from time import monotonic, sleep
from uuid import UUID

from santa_fe import chrome_session


ORIGIN = "https://co-sanjuan-nm.smartgovcommunity.com"
SEARCH_PATH = "/ApplicationPublic/ApplicationSearchAdvanced"
DETAIL_PATH = "/PermittingPublic/PermitLandingPagePublic/Index/"
CASE_TYPE = "Residential Building New Construction"
PORTAL_TITLE = "San Juan County, NM Public Portal"
MAX_RESULTS = 300

FORM = """
const [origin, permitType, dates] = arguments;
if (location.origin !== origin) throw Error('Unexpected San Juan County search origin');
const type = document.getElementById('CaseType.Description');
const issued = document.getElementById('IssuedOn');
const display = document.getElementById('IssuedOn.Display');
const submit = document.getElementById('Search');
if (!type || !issued || !display || !submit || !window.ApplicationSearchAdvanced) return false;
if (![...type.options].some(option => option.value === permitType)) throw Error('Missing county permit type');
type.value = permitType;
issued.value = dates;
display.value = dates;
submit.click();
return true;
"""

RESULTS = r"""
const [origin, resultPath] = arguments;
if (location.origin !== origin) throw Error('Unexpected San Juan County result origin');
if (location.pathname !== resultPath) return null;
const results = document.getElementById('search-results');
if (!results) return null;
const header = results.innerText.split('\n')[0].trim();
const rows = [...results.querySelectorAll('.search-result-item')].map(card => {
  const link = card.querySelector('.search-result-title a');
  return {
    number: link?.textContent.trim(),
    guid: link?.getAttribute('onclick')?.match(/Detail\/([a-f0-9-]{36})/i)?.[1],
    issue: card.innerText.match(/(?:^|\n)Issued,\s*(\d{1,2}\/\d{1,2}\/20\d{2})(?:\s|$)/i)?.[1]
  };
});
return {header, rows};
"""

NEXT = """
const [index] = arguments;
const link = document.querySelector('a[onclick*="gotoPage(' + index + ')"]');
if (!link) throw Error('Missing next San Juan County results page');
link.click();
"""

DETAIL = r"""
const [origin, path, permitType, expectedTitle] = arguments;
if (location.origin !== origin || location.pathname !== path) throw Error('Unexpected San Juan County permit link');
if (document.title.trim() !== expectedTitle) throw Error('Unexpected San Juan County issuer');
const text = cell => cell?.innerText.replace(/\s+/g, ' ').trim();
const rows = [...document.querySelectorAll('table tr')];
const countyType = rows.some(row => row.cells.length === 1 && text(row.cells[0]) === permitType);
const fields = {};
for (const row of rows) {
  if (!row.cells.length) continue;
  const label = text(row.cells[0]);
  if (row.cells.length === 2 && label === 'Issued') fields.issued = text(row.cells[1]);
  if (row.cells.length === 2 && label === 'Record Number') {
    fields.number = text(row.cells[1].querySelector('span'));
    fields.status = text(row.cells[1].querySelector('.case-header-status-badge'));
  }
  if (label === 'Location' && !fields.address) {
    const street = row.nextElementSibling;
    const postal = street?.nextElementSibling;
    fields.address = [text(street?.cells[0]), text(postal?.cells[0])].filter(Boolean).join(', ');
  }
}
return {countyType, ...fields};
"""


def execute(driver, script, *args):
    return driver("execute/sync", {"script": script, "args": args})


def wait_for(read, label):
    deadline = monotonic() + 18
    while monotonic() < deadline:
        value = read()
        if value:
            return value
        sleep(0.25)
    raise RuntimeError(f"San Juan County guest {label} did not load")


def result_page(driver, expected_page):
    target = ORIGIN + SEARCH_PATH + "/Search"

    def read():
        if driver("url", None) != target:
            return None
        result = execute(driver, RESULTS, ORIGIN, SEARCH_PATH + "/Search")
        if not result:
            return None
        header = result["header"]
        if header == "No results found" and expected_page == 1:
            return 0, []
        match = re.fullmatch(r"(?:Page (\d+) of )?([\d,]+) results?", header)
        if not match or int(match[1] or 1) != expected_page:
            return None
        return int(match[2].replace(",", "")), result["rows"]

    return wait_for(read, "results page")


def read_cards(driver, start, end):
    driver("url", {"url": ORIGIN + SEARCH_PATH})
    dates = f"{start:%m/%d/%Y} To {end:%m/%d/%Y}"
    wait_for(lambda: execute(driver, FORM, ORIGIN, CASE_TYPE, dates), "issue-date controls")
    total, rows = result_page(driver, 1)
    if total > MAX_RESULTS:
        raise RuntimeError("San Juan County reported too many results for the bounded window")
    for page in range(1, MAX_RESULTS + 1):
        if len(rows) >= total:
            break
        execute(driver, NEXT, page)
        count, batch = result_page(driver, page + 1)
        if count != total or not batch:
            raise RuntimeError("San Juan County pagination changed its reported result count")
        rows.extend(batch)
    numbers = {row.get("number") for row in rows}
    guids = {row.get("guid") for row in rows}
    if len(rows) != total or len(numbers) != total or len(guids) != total or None in numbers | guids:
        raise RuntimeError("San Juan County permit identities did not reconcile")
    return rows


def verified_record(card, detail, start, end):
    number = card["number"]
    if detail.get("number") != number or not detail["countyType"] or not detail.get("issued"):
        raise RuntimeError(f"San Juan County permit identity, case type or issue date was missing for {number}")
    issue = datetime.strptime(detail["issued"], "%m/%d/%Y").date()
    listed = datetime.strptime(card["issue"], "%m/%d/%Y").date() if card.get("issue") else issue
    if not start <= issue <= end or issue != listed:
        raise RuntimeError(f"San Juan County issue dates did not reconcile for {number}")
    return {
        "number": number,
        "issue": issue.isoformat(),
        "permit_type": CASE_TYPE,
        "address": detail.get("address"),
        "status": detail.get("status"),
    }


def read_san_juan(config, start, end):
    if config["source_url"] != ORIGIN + SEARCH_PATH or type(start) is not date or type(end) is not date or start > end:
        raise RuntimeError("San Juan County requires its official guest search and a bounded issue window")
    records = []
    with chrome_session() as driver:
        for card in read_cards(driver, start, end):
            path = DETAIL_PATH + str(UUID(card["guid"]))
            url = ORIGIN + path
            driver("url", {"url": url})
            detail = execute(driver, DETAIL, ORIGIN, path, CASE_TYPE, PORTAL_TITLE)
            records.append((verified_record(card, detail, start, end), url))
    return records
