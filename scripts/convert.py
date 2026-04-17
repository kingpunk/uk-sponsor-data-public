import sys
import csv
import json
import string
import hashlib
from datetime import date
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
CSV_PATH = PROJECT_ROOT / "data" / "raw" / "sponsors.csv"
SPONSORS_JSON_PATH = PROJECT_ROOT / "data" / "sponsors.json"
META_JSON_PATH = PROJECT_ROOT / "data" / "meta.json"

REQUIRED_COLUMNS = frozenset({
    "Organisation Name",
    "Town/City",
    "County",
    "Type & Rating",
    "Route",
})
MIN_DATA_ROWS = 1
DELTA_THRESHOLD = 0.8

REPLACEMENT_CHAR = "\ufffd"

STRIP_SUFFIXES = frozenset({
    "ltd", "limited", "llp", "plc", "inc",
    "group", "uk", "holdings", "services",
})
TA_SEPARATOR = "t/a"
COUNTRY = "United Kingdom"


class ValidationError(Exception):
    pass


def normalise_key(name: str) -> str:
    name = name.lower()
    name = name.translate(str.maketrans("", "", string.punctuation))
    words = [w for w in name.split() if w not in STRIP_SUFFIXES]
    return " ".join(words)


def parse_ta_name(raw_name: str) -> tuple | None:
    idx = raw_name.lower().find(TA_SEPARATOR)
    if idx == -1:
        return None
    legal_raw = raw_name[:idx].strip()
    trading_raw = raw_name[idx + len(TA_SEPARATOR):].strip()
    if not trading_raw:
        # T/A with no trading name — use legal name as primary, no secondary key
        return (legal_raw, "", legal_raw) if legal_raw else None
    return (trading_raw, legal_raw, trading_raw)


def _merge_route(entry: dict, route: str) -> None:
    if route not in entry["routes"]:
        entry["routes"].append(route)


def _upsert_entry(
    sponsors: dict, key: str, display_name: str, route: str
) -> dict:
    if key in sponsors:
        _merge_route(sponsors[key], route)
    else:
        sponsors[key] = {"name": display_name, "country": COUNTRY, "routes": [route]}
    return sponsors[key]


def _process_ta_row(
    sponsors: dict, ta_result: tuple, route: str
) -> None:
    trading_raw, legal_raw, display_name = ta_result
    primary_key = normalise_key(trading_raw)
    secondary_key = normalise_key(legal_raw)
    if not primary_key:
        print(f"Warning: empty key after normalisation for '{trading_raw}'", file=sys.stderr)
        return
    entry = _upsert_entry(sponsors, primary_key, display_name, route)
    if secondary_key:
        sponsors[secondary_key] = entry


def build_sponsor_dict(rows: list) -> dict:
    sponsors: dict = {}
    for row in rows:
        raw_name = row["Organisation Name"].strip()
        route = row["Route"].strip()
        if not raw_name or not route:
            continue
        ta_result = parse_ta_name(raw_name)
        if ta_result is not None:
            _process_ta_row(sponsors, ta_result, route)
        else:
            key = normalise_key(raw_name)
            if not key:
                print(f"Warning: empty key after normalisation for  '{raw_name}'", file=sys.stderr)
                continue
            _upsert_entry(sponsors, key, raw_name, route)
    return sponsors


def validate_csv_exists() -> None:
    if not CSV_PATH.is_file():
        print("CSV file not found: data/raw/sponsors.csv", file=sys.stderr)
        sys.exit(1)


def validate_columns(header_row: list) -> None:
    missing = REQUIRED_COLUMNS - set(header_row)
    if missing:
        print(f"Missing required columns: {sorted(missing)}", file=sys.stderr)
        print(f"Found columns: {sorted(header_row)}", file=sys.stderr)
        sys.exit(1)


def validate_row_count(row_count: int) -> None:
    if row_count < MIN_DATA_ROWS:
        print("CSV contains no data rows", file=sys.stderr)
        sys.exit(1)


def load_previous_count() -> int | None:
    if not SPONSORS_JSON_PATH.is_file():
        return None
    try:
        data = json.loads(SPONSORS_JSON_PATH.read_text(encoding="utf-8"))
        return len(data)
    except json.JSONDecodeError:
        print("Warning: could not parse existing sponsors.json", file=sys.stderr)
        return None
    except OSError as exc:
        print(f"Warning: could not read existing sponsors.json: {exc}", file=sys.stderr)
        return None


def _check_entry_fields(sponsors: dict) -> None:
    for key, entry in sponsors.items():
        name_ok = isinstance(entry.get("name"), str) and entry["name"]
        country_ok = isinstance(entry.get("country"), str) and entry["country"]
        routes = entry.get("routes")
        routes_ok = isinstance(routes, list) and len(routes) >= 1
        if not (name_ok and country_ok and routes_ok):
            raise ValidationError(f"entry '{key}' missing required fields")


def validate_sponsors(sponsors: dict, previous_count: int | None) -> None:
    if not isinstance(sponsors, dict):
        raise ValidationError("output is not a dict")
    if len(sponsors) < 1:
        raise ValidationError("output has no entries")
    _check_entry_fields(sponsors)
    if previous_count is not None:
        new_pct = len(sponsors) / previous_count * 100
        if len(sponsors) < previous_count * DELTA_THRESHOLD:
            raise ValidationError(
                f"delta guard: {previous_count} -> {len(sponsors)} ({new_pct:.1f}%) — below 80% threshold"
            )


def read_csv_rows() -> list:
    rows = []
    try:
        f_handle = open(CSV_PATH, encoding="utf-8", errors="replace", newline="")
    except OSError as exc:
        print(f"Cannot open CSV: {exc}", file=sys.stderr)
        sys.exit(1)
    with f_handle:
        reader = csv.DictReader(f_handle)
        validate_columns(list(reader.fieldnames or []))
        for row_number, row in enumerate(reader, start=1):
            if any(REPLACEMENT_CHAR in value for value in row.values()):
                print(f"Encoding error on row {row_number}", file=sys.stderr)
            rows.append(row)
    validate_row_count(len(rows))
    return rows


def write_sponsors(sponsors: dict) -> None:
    content = json.dumps(sponsors, indent=2, ensure_ascii=False)
    try:
        SPONSORS_JSON_PATH.write_text(content, encoding="utf-8")
    except OSError as exc:
        print(f"Cannot write sponsors.json: {exc}", file=sys.stderr)
        sys.exit(1)


def write_meta(entry_count: int) -> None:
    try:
        content_bytes = SPONSORS_JSON_PATH.read_bytes()
    except OSError as exc:
        print(f"Cannot read sponsors.json for hash: {exc}", file=sys.stderr)
        sys.exit(1)
    sha256 = hashlib.sha256(content_bytes).hexdigest()
    meta = {
        "hash": sha256,
        "generated_at": date.today().isoformat(),
        "entry_count": entry_count,
    }
    try:
        META_JSON_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    except OSError as exc:
        print(f"Cannot write meta.json: {exc}", file=sys.stderr)
        sys.exit(1)


def print_summary(
    status: str,
    previous_count: int | None,
    new_count: int,
    failure_reason: str | None = None,
) -> None:
    prev_str = str(previous_count) if previous_count is not None else "none"
    if previous_count is not None:
        delta_str = f"{new_count / previous_count * 100:.1f}%"
    else:
        delta_str = "N/A"
    print(f"Status: {status}")
    print(f"Previous: {prev_str}")
    print(f"New: {new_count}")
    print(f"Delta: {delta_str}")
    if status == "FAILED" and failure_reason is not None:
        print(f"Reason: {failure_reason}")
    if status == "SUCCESS":
        print(f"Written: {SPONSORS_JSON_PATH}")
        print(f"Written: {META_JSON_PATH}")


def main() -> None:
    previous_count = load_previous_count()
    validate_csv_exists()
    rows = read_csv_rows()
    sponsors = build_sponsor_dict(rows)
    try:
        validate_sponsors(sponsors, previous_count)
    except ValidationError as exc:
        print_summary("FAILED", previous_count, len(sponsors), str(exc))
        sys.exit(1)
    write_sponsors(sponsors)
    write_meta(len(sponsors))
    print_summary("SUCCESS", previous_count, len(sponsors))


if __name__ == "__main__":
    main()
