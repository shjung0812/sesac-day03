"""Collect the first ten pages of AI Times' article list into a local CSV."""

import argparse
import csv
import html
import json
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


LIST_URL = "https://www.aitimes.com/news/articleList.html?view_type=sm"
AJAX_URL = "https://www.aitimes.com/news/ajaxArticlePaging.php"
ARTICLE_URL = "https://www.aitimes.com/news/articleView.html"
MAX_PAGES = 10
FIELDS = ["제목", "날짜", "기자", "링크"]
AJAX_FIELDS = [
    "total",
    "list_per_page",
    "page_per_page",
    "page",
    "sc_section_code",
    "sc_sub_section_code",
    "sc_serial_code",
    "sc_area",
    "sc_level",
    "sc_article_type",
    "sc_view_level",
    "sc_sdate",
    "sc_edate",
    "sc_serial_number",
    "sc_word",
    "sc_word2",
    "sc_andor",
    "sc_order_by",
    "view_type",
    "sc_multi_code",
    "sc_is_image",
    "sc_is_movie",
    "sc_user_name",
    "box_idxno",
]
USER_AGENT = "Mozilla/5.0 (compatible; AITimesListCollector/1.0)"
PARAM_RE = re.compile(r"params\[['\"]([^'\"]+)['\"]\]\s*=\s*['\"]([^'\"]*)['\"]")
FULL_DATE_RE = re.compile(
    r"(?P<year>20\d{2})[-./](?P<month>\d{1,2})[-./](?P<day>\d{1,2})"
    r"(?:[ T](?P<hour>\d{1,2}):(?P<minute>\d{2}))?"
)
SHORT_DATE_RE = re.compile(r"(?<!\d)(?P<month>\d{1,2})[-./](?P<day>\d{1,2})(?!\d)")
TIME_RE = re.compile(r"(?<!\d)(?P<hour>\d{1,2}):(?P<minute>\d{2})(?!\d)")


def clean_text(value):
    return " ".join(str(value or "").split())


def decode_site_text(value):
    """Decode the URL-encoded text values returned by the site's list API."""
    return clean_text(html.unescape(unquote(str(value or "").replace("+", " "))))


class SiteParamsParser(HTMLParser):
    """Read only the page settings needed to call the site's list endpoint."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def parse_site_params(page_html):
    parser = SiteParamsParser()
    parser.feed(page_html)
    script_text = "\n".join(parser.parts)
    params = dict(PARAM_RE.findall(script_text))
    required = ("total", "list_per_page", "page_per_page", "view_type")
    missing = [name for name in required if not params.get(name)]
    if missing:
        raise RuntimeError(
            "목록 페이지에서 페이지 요청 설정을 찾지 못했습니다: "
            + ", ".join(missing)
        )
    return params


def canonical_link(value):
    absolute = urljoin(LIST_URL, str(value or "").strip())
    parts = urlsplit(absolute)
    query = parse_qs(parts.query)
    idxno = (query.get("idxno") or [""])[0]
    if idxno:
        # The site's list link adds page/total tracking values. idxno identifies
        # the article, so keep the saved URL stable if it moves to another page.
        return urlunsplit(("https", "www.aitimes.com", "/news/articleView.html", urlencode({"idxno": idxno}), ""))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def normalize_date(pub_date, view_date, view_time):
    date_text = decode_site_text(pub_date)
    time_text = decode_site_text(view_time)

    full_match = FULL_DATE_RE.search(date_text) or FULL_DATE_RE.search(
        decode_site_text(view_date)
    )
    if full_match:
        year = int(full_match.group("year"))
        month = int(full_match.group("month"))
        day = int(full_match.group("day"))
        hour = full_match.group("hour")
        minute = full_match.group("minute")
        if hour is None:
            time_match = TIME_RE.search(date_text) or TIME_RE.search(time_text)
            if not time_match:
                raise ValueError(f"시각을 확인할 수 없습니다: {pub_date!r}")
            hour, minute = time_match.group("hour"), time_match.group("minute")
        return datetime(year, month, day, int(hour), int(minute)).strftime(
            "%Y-%m-%d %H:%M"
        )

    short_date = SHORT_DATE_RE.search(date_text) or SHORT_DATE_RE.search(
        decode_site_text(view_date)
    )
    time_match = TIME_RE.search(date_text) or TIME_RE.search(time_text)
    if not short_date or not time_match:
        raise ValueError(
            f"게시 날짜를 YYYY-MM-DD HH:MM으로 바꿀 수 없습니다: "
            f"{pub_date!r}, {view_date!r}, {view_time!r}"
        )

    month = int(short_date.group("month"))
    day = int(short_date.group("day"))
    today = datetime.now().astimezone().date()
    candidate_years = (today.year - 1, today.year, today.year + 1)
    valid_dates = []
    for year in candidate_years:
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        valid_dates.append(candidate)
    if not valid_dates:
        raise ValueError(f"잘못된 게시 날짜입니다: {pub_date!r}, {view_date!r}")
    article_date = min(valid_dates, key=lambda candidate: abs((candidate - today).days))
    return datetime(
        article_date.year,
        article_date.month,
        article_date.day,
        int(time_match.group("hour")),
        int(time_match.group("minute")),
    ).strftime("%Y-%m-%d %H:%M")


def make_row(item):
    idxno = str(item.get("idxno") or "").strip()
    if not idxno:
        raise ValueError("목록 자료에 기사 번호(idxno)가 없습니다.")
    article_url = canonical_link(f"{ARTICLE_URL}?{urlencode({'idxno': idxno})}")
    return {
        "제목": decode_site_text(item.get("title")),
        "날짜": normalize_date(
            item.get("pub_date"), item.get("viewDate"), item.get("viewTime")
        ),
        "기자": decode_site_text(item.get("user_name")),
        "링크": article_url,
    }


def load_existing(csv_path):
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return {}
    records = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            link = canonical_link(row.get("링크", ""))
            if not link or link.endswith("articleList.html?view_type=sm"):
                continue
            records[link] = {field: row.get(field, "") for field in FIELDS}
            records[link]["링크"] = link
    return records


def atomic_write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as temp_file:
            temp_path = Path(temp_file.name)
            json.dump(value, temp_file, ensure_ascii=False, indent=2)
            temp_file.write("\n")
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def save_csv(csv_path, records):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8-sig", newline="", dir=csv_path.parent,
            prefix=f".{csv_path.name}.", suffix=".tmp", delete=False
        ) as csv_file:
            temp_path = Path(csv_file.name)
            writer = csv.DictWriter(csv_file, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(records.values())
            csv_file.flush()
            os.fsync(csv_file.fileno())
        os.replace(temp_path, csv_path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def load_completed_page(checkpoint_path, csv_path):
    if not csv_path.exists() or not checkpoint_path.exists():
        return 0
    try:
        with checkpoint_path.open("r", encoding="utf-8") as checkpoint_file:
            completed = int(json.load(checkpoint_file).get("completed_page", 0))
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(f"체크포인트를 읽지 못했습니다: {error}") from error
    if not 0 <= completed <= MAX_PAGES:
        raise RuntimeError(f"체크포인트의 쪽 번호가 올바르지 않습니다: {completed}")
    return completed


class SiteClient:
    def __init__(self, delay_seconds=1, retries=3):
        self.delay_seconds = delay_seconds
        self.retries = retries
        self.last_request_at = None

    def get(self, url, referer=None):
        last_error = None
        for attempt in range(self.retries):
            if self.last_request_at is not None:
                elapsed = time.monotonic() - self.last_request_at
                remaining = self.delay_seconds - elapsed
                if remaining > 0:
                    time.sleep(remaining)
            headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html, */*"}
            if referer:
                headers["Referer"] = referer
            request = Request(url, headers=headers)
            self.last_request_at = time.monotonic()
            try:
                with urlopen(request, timeout=30) as response:
                    return response.read()
            except (HTTPError, URLError, TimeoutError, OSError) as error:
                last_error = str(error)
                if attempt + 1 < self.retries:
                    print(
                        f"요청 실패: {last_error}; {self.delay_seconds}초 후 재시도 "
                        f"({attempt + 2}/{self.retries})",
                        file=sys.stderr,
                    )
        raise RuntimeError(f"요청을 완료하지 못했습니다: {last_error}")


def request_list_page(client, params, page_no):
    request_params = {name: params.get(name, "") for name in AJAX_FIELDS}
    request_params["page"] = str(page_no)
    url = f"{AJAX_URL}?{urlencode(request_params)}"
    body = client.get(url, referer=LIST_URL)
    try:
        result = json.loads(body.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{page_no}쪽 응답을 JSON으로 읽지 못했습니다: {error}") from error
    if result.get("result") != "success":
        raise RuntimeError(
            f"{page_no}쪽 목록 요청 실패: {result.get('msg') or '사이트 오류'}"
        )
    rows = result.get("data")
    if not isinstance(rows, list):
        raise RuntimeError(f"{page_no}쪽 응답에 기사 목록(data)이 없습니다.")
    return rows


def collect(output_path, checkpoint_path, delay_seconds=1):
    records = load_existing(output_path)
    completed_page = load_completed_page(checkpoint_path, output_path)
    if completed_page >= MAX_PAGES:
        print(f"이미 {MAX_PAGES}쪽까지 처리했습니다. 추가 요청 없이 종료합니다.")
        return

    client = SiteClient(delay_seconds=delay_seconds)
    page_html = client.get(LIST_URL).decode("utf-8", errors="replace")
    params = parse_site_params(page_html)
    print(
        f"목록 설정 확인 완료. {completed_page + 1}쪽부터 "
        f"최대 {MAX_PAGES}쪽까지 이어서 수집합니다."
    )

    for page_no in range(completed_page + 1, MAX_PAGES + 1):
        items = request_list_page(client, params, page_no)
        if not items:
            atomic_write_json(
                checkpoint_path,
                {"completed_page": page_no, "max_pages": MAX_PAGES},
            )
            print(f"{page_no}쪽 목록이 비어 있어 수집을 마칩니다.")
            break

        new_count = 0
        for item in items:
            row = make_row(item)
            key = canonical_link(row["링크"])
            if key in records:
                continue
            records[key] = row
            new_count += 1

        save_csv(output_path, records)
        atomic_write_json(
            checkpoint_path,
            {"completed_page": page_no, "max_pages": MAX_PAGES},
        )
        print(
            f"{page_no}/{MAX_PAGES}쪽: {len(items)}개 확인, "
            f"신규 {new_count}개 저장 (누적 {len(records)}개)"
        )

    print(f"완료: {len(records)}개 저장 → {output_path.resolve()}")


def main():
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="AI타임스 기사 목록 최대 10쪽을 로컬 CSV로 수집합니다."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=script_dir / "news_aitimes.csv",
        help="CSV 저장 경로 (기본값: collect/news_aitimes.csv)",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=script_dir / ".news_aitimes_checkpoint.json",
        help="진행 정보 경로 (기본값: collect/.news_aitimes_checkpoint.json)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="요청 사이 최소 대기 초 (기본값: 1초)",
    )
    args = parser.parse_args()
    if args.delay < 1:
        parser.error("과제 조건에 따라 --delay는 1초 이상이어야 합니다.")
    try:
        collect(args.output.resolve(), args.checkpoint.resolve(), args.delay)
    except KeyboardInterrupt:
        print("중단했습니다. 저장된 쪽까지 보존되어 다시 실행하면 이어서 진행합니다.")
    except (OSError, RuntimeError, ValueError) as error:
        print(f"수집 중 오류: {error}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
