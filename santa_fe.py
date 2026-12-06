"""Read Santa Fe's issue-date search in the public City self-service portal."""

from contextlib import contextmanager, suppress
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
from shutil import which
import socket
from subprocess import DEVNULL, Popen, TimeoutExpired
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from uuid import UUID
from zoneinfo import ZoneInfo


PORTAL = "https://santafenm-energovpub.tylerhost.net/apps/selfservice/SantaFeNMProd"
SEARCH_BASE = "/apps/selfservice/api/energov/search/"
TENANT = {
    "tenantid": "1",
    "tenantname": "SantaFeNMProd",
    "tyler-tenanturl": "SantaFeNMProd",
    "tyler-tenant-culture": "en-US",
}
ISSUED_SINGLE_FAMILY = (
    2, "New Single Family Detached Dwelling Unit", "Single Family Detached", "Issued",
)
PAGE_SIZE = 25
MAX_PAGES_PER_WEEK = 18
MOUNTAIN = ZoneInfo("America/Denver")
PUBLIC_SEARCH = """
const [origin, path, headers, body, done] = arguments;
if (location.origin !== origin) {
  done({error: 'The City guest search redirected away from the official website.'});
  return;
}
const text = document.body.innerText;
if (/access denied|verify you are human|authentication required|not a valid tenant|captcha/i.test(text)) {
  done({error: 'The City guest search is not publicly accessible.'});
  return;
}
if (!document.getElementById('SearchModule')) {
  done({error: 'The City guest search did not open.'});
  return;
}
const options = {headers, signal: AbortSignal.timeout(15000), redirect: 'error'};
if (body !== null) {
  options.method = 'POST';
  options.headers['Content-Type'] = 'application/json;charset=UTF-8';
  options.body = JSON.stringify(body);
}
fetch(path, options).then(async response => {
  done({status: response.status, data: response.ok ? await response.json() : null});
}).catch(() => done({error: 'The City guest search request failed.'}));
"""


def driver_path():
    folder = os.environ.get("CHROMEWEBDRIVER")
    bundled = Path(folder) / "chromedriver" if folder else None
    path = str(bundled) if bundled and bundled.is_file() else which("chromedriver")
    if path is None:
        raise RuntimeError("Santa Fe requires the runner's installed ChromeDriver")
    return path


@contextmanager
def chrome_session():
    """Use the preinstalled runner driver and a fresh, signed-out browser."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    driver = Popen(
        [driver_path(), f"--port={port}", "--allowed-ips=127.0.0.1"],
        stdout=DEVNULL, stderr=DEVNULL,
    )
    client = build_opener(ProxyHandler({}))

    def command(route, payload=None, method=None):
        body = json.dumps(payload).encode() if payload is not None else None
        url = Request(
            f"http://127.0.0.1:{port}/{route}", data=body, method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with client.open(url, timeout=40) as response:
                return json.load(response)["value"]
        except HTTPError as error:
            raise RuntimeError(f"ChromeDriver command failed (HTTP {error.code})") from error

    session = None
    try:
        deadline = monotonic() + 8
        while monotonic() < deadline:
            if driver.poll() is not None:
                raise RuntimeError("Installed ChromeDriver exited before initialization")
            try:
                if command("status").get("ready"):
                    break
            except OSError:
                pass
            sleep(0.1)
        else:
            raise RuntimeError("Installed ChromeDriver did not initialize")

        started = command("session", {"capabilities": {"alwaysMatch": {
            "browserName": "chrome",
            "pageLoadStrategy": "eager",
            "timeouts": {"script": 18000, "pageLoad": 28000},
            "goog:chromeOptions": {"args": ["--headless=new", "--disable-dev-shm-usage"]},
        }}})
        session = "session/" + started["sessionId"]
        yield lambda route, payload: command(f"{session}/{route}", payload)
    finally:
        try:
            if session:
                with suppress(OSError, RuntimeError):
                    command(session, method="DELETE")
        finally:
            driver.terminate()
            try:
                driver.wait(timeout=8)
            except TimeoutExpired:
                driver.kill()
                driver.wait()


def browser_search(driver, path, body=None):
    result = driver("execute/async", {"script": PUBLIC_SEARCH, "args": [
        f"https://{urlsplit(PORTAL).netloc}", SEARCH_BASE + path, TENANT.copy(), body,
    ]})
    if result.get("error"):
        raise RuntimeError(result["error"])
    if result.get("status") != 200:
        raise RuntimeError(f"City guest search returned HTTP {result.get('status')}")
    payload = result.get("data") or {}
    if payload.get("Success") is not True or not isinstance(payload.get("Result"), dict):
        raise RuntimeError("City guest search returned no valid results")
    return payload["Result"]


def civil_midnight(day):
    return (
        datetime.combine(day, time(), MOUNTAIN).astimezone(timezone.utc)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def read_week(guest, template, start, end):
    expected_total = expected_pages = None
    rows = []
    for index in range(1, MAX_PAGES_PER_WEEK + 1):
        result = guest("search", {
            **template, "Keyword": "", "ExactMatch": True, "SearchModule": 2,
            "FilterModule": 1, "SearchMainAddress": False, "PageNumber": 0,
            "PageSize": 0, "SortBy": "relevance", "SortAscending": True,
            "PermitCriteria": {
                **template["PermitCriteria"], "PermitTypeId": "none", "PermitStatusId": "none",
                "IssueDateFrom": civil_midnight(start), "IssueDateTo": civil_midnight(end),
                "SearchMainAddress": False, "EnableDescriptionSearch": False,
                "PageNumber": index, "PageSize": PAGE_SIZE,
                "SortBy": "PermitNumber.keyword", "SortAscending": False,
            },
        })
        total, pages, batch = (
            result["TotalFound"], result["TotalPages"], result["EntityResults"],
        )
        if index == 1:
            expected_total, expected_pages = total, pages
        if (
            type(total) is not int or total < 0 or type(pages) is not int
            or pages != (total + PAGE_SIZE - 1) // PAGE_SIZE
            or total != expected_total or pages != expected_pages or pages > MAX_PAGES_PER_WEEK
            or not isinstance(batch, list)
            or len(batch) != min(PAGE_SIZE, max(0, total - (index - 1) * PAGE_SIZE))
        ):
            raise RuntimeError("City guest permit pagination did not reconcile")
        rows.extend(batch)
        if index >= pages:
            return rows
    raise RuntimeError("City guest permit pagination exceeded the bounded window")


def collect_windows(guest, start, end):
    template = guest("criteria")
    criteria = template.get("PermitCriteria", {})
    if not {"IssueDateFrom", "IssueDateTo"} <= set(criteria):
        raise RuntimeError("City guest criteria no longer provide an official issue-date filter")
    seen_ids, seen_cases = set(), set()
    accepted = []
    while start <= end:
        window_end = min(start + timedelta(days=6), end)
        for row in read_week(guest, template, start, window_end):
            case = str(UUID(row["CaseId"]))
            number = row["CaseNumber"].strip().upper()
            issue = date.fromisoformat(row["IssueDate"][:10])
            if not number or number in seen_ids or case in seen_cases or not start <= issue <= window_end:
                raise RuntimeError("City guest permit identities or issue dates did not reconcile")
            seen_ids.add(number)
            seen_cases.add(case)
            stage = tuple(row[key] for key in ("ModuleName", "CaseType", "CaseWorkclass", "CaseStatus"))
            if stage == ISSUED_SINGLE_FAMILY:
                accepted.append((row, f"{PORTAL}#/permit/{case}"))
        start = window_end + timedelta(days=1)
    return accepted


def read_santa_fe(config, start, end):
    if config["source_url"] != PORTAL + "#/search":
        raise RuntimeError("Santa Fe source must use the official City guest search")
    with chrome_session() as driver:
        driver("url", {"url": config["source_url"]})
        deadline = monotonic() + 15
        while monotonic() < deadline:
            ready = driver("execute/sync", {
                "script": "return Boolean(document.querySelector('#SearchModule option[label=Permit]'));",
                "args": [],
            })
            if ready:
                return collect_windows(lambda path, body=None: browser_search(driver, path, body), start, end)
            sleep(0.25)
    raise RuntimeError("Official City guest permit search did not become available")
