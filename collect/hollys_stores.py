"""Collect every store listed on the public Hollys store-search pages.

The site renders each page as HTML. Pagination submits GET
`/store/korea/korStore2.do?pageNo=N`; store rows expose a stable branch ID
through `storeView(ID)`. The output is checkpointed after every page, so
rerunning this script revisits pages and adds only IDs not already in the CSV.
"""

import argparse
import csv
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE_URL = "https://www.hollys.co.kr/store/korea/korStore2.do"
DETAIL_URL = "https://www.hollys.co.kr/store/korea/korStoreDetail2.do"
FIELDS = [
    "store_id",
    "region",
    "store_name",
    "status",
    "address",
    "services",
    "phone",
    "detail_url",
    "source_page",
    "collected_at",
]
USER_AGENT = "Mozilla/5.0 (compatible; HollysStoreListCollector/1.0)"
STORE_ID_RE = re.compile(r"storeView\s*\(\s*(\d+)\s*\)")


def clean_text(parts):
    return " ".join("".join(parts).split())


class StorePageParser(HTMLParser):
    """Read store rows from the server-rendered `tb_store` table."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_store_table = False
        self.in_tbody = False
        self.row = None
        self.cell = None
        self.rows = []
        self.table_found = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        if tag == "table" and "tb_store" in classes:
            self.in_store_table = True
            self.table_found = True
            return

        if not self.in_store_table:
            return

        if tag == "tbody":
            self.in_tbody = True
        elif tag == "tr" and self.in_tbody:
            self.row = {"cells": [], "store_id": ""}
        elif tag == "td" and self.row is not None:
            self.cell = {"text": [], "services": []}
        elif self.cell is not None and tag == "img":
            alt = (attrs.get("alt") or "").strip()
            if alt:
                self.cell["services"].append(alt)

        if self.row is not None:
            store_id_match = STORE_ID_RE.search(attrs.get("onclick", ""))
            if store_id_match:
                self.row["store_id"] = store_id_match.group(1)

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"].append(data)

    def handle_endtag(self, tag):
        if not self.in_store_table:
            return

        if tag == "td" and self.cell is not None and self.row is not None:
            self.cell["text"] = clean_text(self.cell["text"])
            self.cell["services"] = list(dict.fromkeys(self.cell["services"]))
            self.row["cells"].append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            cells = self.row["cells"]
            if len(cells) >= 6:
                values = [cell["text"] for cell in cells]
                store_id = self.row["store_id"]
                if store_id:
                    self.rows.append(
                        {
                            "store_id": store_id,
                            "region": values[0],
                            "store_name": values[1],
                            "status": values[2],
                            "address": values[3],
                            "services": "; ".join(cells[4]["services"]),
                            "phone": values[5],
                        }
                    )
            self.row = None
        elif tag == "tbody":
            self.in_tbody = False
        elif tag == "table":
            self.in_store_table = False


def request_page(page_no, retries):
    url = f"{BASE_URL}?{urlencode({'pageNo': page_no})}"
    request = Request(url, headers={"User-Agent": USER_AGENT})
    last_error = None

    for attempt in range(retries):
        try:
            with urlopen(request, timeout=30) as response:
                body = response.read().decode("utf-8", errors="replace")
                parser = StorePageParser()
                parser.feed(body)
                if not parser.table_found:
                    raise RuntimeError(
                        f"{url} 응답에서 매장 목록 테이블(tb_store)을 찾지 못했습니다."
                    )
                return url, parser.rows
        except HTTPError as error:
            last_error = f"HTTP {error.code}"
        except (URLError, TimeoutError, OSError, RuntimeError) as error:
            last_error = str(error)

        if attempt + 1 < retries:
            wait_seconds = min(2**attempt, 8)
            print(
                f"페이지 {page_no}: {last_error}; {wait_seconds}초 후 재시도 "
                f"({attempt + 2}/{retries})",
                file=sys.stderr,
            )
            time.sleep(wait_seconds)

    raise RuntimeError(f"페이지 {page_no} 수집 실패: {last_error}")


def record_key(row):
    store_id = (row.get("store_id") or "").strip()
    if store_id:
        return store_id
    return "|".join(
        (
            (row.get("store_name") or "").strip(),
            (row.get("address") or "").strip(),
        )
    )


def load_existing(path):
    if not path.exists() or path.stat().st_size == 0:
        return {}

    records = {}
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            if not any(row.values()):
                continue
            for field in FIELDS:
                row.setdefault(field, "")
            records[record_key(row)] = {field: row.get(field, "") for field in FIELDS}
    return records


def save_checkpoint(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8-sig",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as csv_file:
            temp_path = Path(csv_file.name)
            writer = csv.DictWriter(csv_file, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records.values())
            csv_file.flush()
            os.fsync(csv_file.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def collect(output_path, delay, retries):
    records = load_existing(output_path)
    starting_count = len(records)
    page_no = 1

    while True:
        source_url, rows = request_page(page_no, retries)
        if not rows:
            if page_no == 1:
                raise RuntimeError("첫 페이지에서 매장을 찾지 못했습니다.")
            print(f"페이지 {page_no}에 매장이 없어 마지막 페이지로 판단했습니다.")
            break

        collected_at = datetime.now().astimezone().isoformat(timespec="seconds")
        new_count = 0
        for row in rows:
            key = record_key(row)
            if key in records:
                continue
            store_id = row["store_id"]
            row.update(
                {
                    "detail_url": f"{DETAIL_URL}?{urlencode({'pageNo': 1, 'branchId': store_id})}",
                    "source_page": source_url,
                    "collected_at": collected_at,
                }
            )
            records[key] = row
            new_count += 1

        # Save a complete page atomically. A crash later leaves this checkpoint intact.
        save_checkpoint(output_path, records)
        print(
            f"페이지 {page_no}: {len(rows)}개 확인, 신규 {new_count}개 저장 "
            f"(누적 {len(records)}개)"
        )

        page_no += 1
        if delay > 0:
            time.sleep(delay)

    print(
        f"완료: 신규 {len(records) - starting_count}개, 전체 {len(records)}개 "
        f"→ {output_path.resolve()}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="할리스 매장 목록 전체 페이지를 CSV로 수집합니다."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path.cwd() / "hollys_stores.csv",
        help="CSV 저장 경로 (기본값: 현재 폴더의 hollys_stores.csv)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.4,
        help="페이지 요청 간 대기 시간(초, 기본값: 0.4)",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=4,
        help="페이지별 최대 시도 횟수(기본값: 4)",
    )
    args = parser.parse_args()

    try:
        collect(args.output, max(args.delay, 0), max(args.retries, 1))
    except (OSError, RuntimeError, csv.Error) as error:
        print(f"수집을 중단했습니다: {error}", file=sys.stderr)
        print("저장된 페이지는 유지됩니다. 같은 명령을 다시 실행하면 이어서 수집합니다.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
