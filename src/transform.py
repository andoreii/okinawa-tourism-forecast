import re
import unicodedata
from pathlib import Path

import duckdb
import holidays
import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
DB = PROC / "okinawa.duckdb"
SQL = ROOT / "sql"

COUNTRY_JP = {
    "台湾": "taiwan", "韓国": "korea", "中国本土": "china", "香港": "hong_kong",
    "アメリカ": "usa", "カナダ": "canada", "イギリス(本国)": "uk", "イギリス": "uk",
    "フランス": "france", "タイ": "thailand", "シンガポール": "singapore",
    "マレーシア": "malaysia", "インドネシア": "indonesia", "オーストラリア": "australia",
    "その他": "other", "外国人総数": "foreign_total",
}

# jnto uses slightly different names
JNTO_JP = {
    "韓国": "korea", "中国": "china", "台湾": "taiwan", "香港": "hong_kong",
    "タイ": "thailand", "シンガポール": "singapore", "マレーシア": "malaysia",
    "インドネシア": "indonesia", "米国": "usa", "カナダ": "canada", "英国": "uk",
    "フランス": "france", "豪州": "australia",
}

HOLIDAY_CODES = {
    "taiwan": "TW", "korea": "KR", "china": "CN", "hong_kong": "HK", "usa": "US",
    "canada": "CA", "uk": "GB", "france": "FR", "thailand": "TH", "singapore": "SG",
    "malaysia": "MY", "indonesia": "ID", "australia": "AU", "domestic": "JP",
}


def norm(v):
    # half-width katakana, full-width digits, stray spaces/newlines all over these sheets
    if v is None:
        return ""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(v)))


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def sheet_rows(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


def find_month_row(rows, start=0):
    # first row labelled 月間 (monthly), the rest of the table is ytd / yoy stuff
    for i in range(start, len(rows)):
        if any(norm(c) == "月間" for c in rows[i]):
            return i
    raise ValueError("no 月間 row")


def parse_table1(rows):
    i = find_month_row(rows)
    nums = [c for c in rows[i] if is_num(c)]
    total, domestic, foreign = nums[0], nums[1], nums[2]
    # each number rounded to 100 separately so allow a bit of slack
    assert abs(total - domestic - foreign) <= 200, (total, domestic, foreign)
    return {"domestic": domestic, "foreign_total": foreign}


def parse_table3(rows):
    hdr = None
    for i, r in enumerate(rows):
        if any(norm(c) == "外国人総数" for c in r):
            hdr = i
            break
    if hdr is None:
        raise ValueError("no 外国人総数 header")
    cols = {}
    for j, c in enumerate(rows[hdr]):
        name = norm(c)
        if name in COUNTRY_JP:
            cols[j] = COUNTRY_JP[name]
    i = find_month_row(rows, hdr + 1)
    out = {}
    for j, country in cols.items():
        v = rows[i][j]
        out[country] = v if is_num(v) else None
    parts = sum(v for k, v in out.items() if k != "foreign_total" and v is not None)
    assert abs(parts - out["foreign_total"]) <= 1000, (parts, out["foreign_total"])
    return out


def parse_okinawa():
    recs = []
    for p in sorted((RAW / "okinawa").glob("fy*.xlsx")):
        fy = int(p.stem[2:])
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        for name in wb.sheetnames:
            m = re.match(r"(\d+)月\((\d)表\)", norm(name))
            if not m or m.group(2) not in ("1", "3"):
                continue
            month = int(m.group(1))
            year = fy if month >= 4 else fy + 1
            rows = sheet_rows(wb[name])
            vals = parse_table1(rows) if m.group(2) == "1" else parse_table3(rows)
            for k, v in vals.items():
                recs.append((f"{year}-{month:02d}-01", k, v, False, p.name))

    for p in sorted((RAW / "okinawa").glob("monthly_*.xlsx")):
        m = re.match(r"monthly_(\d{4})-(\d{2})_(kakutei|sokuhou)", p.stem)
        ym, prelim = f"{m.group(1)}-{m.group(2)}-01", m.group(3) == "sokuhou"
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        for k, v in parse_table1(sheet_rows(wb["月報第１表"])).items():
            recs.append((ym, k, v, prelim, p.name))
        # prelim reports don't have the country table
        if "月報第３表" in wb.sheetnames:
            for k, v in parse_table3(sheet_rows(wb["月報第３表"])).items():
                if k != "foreign_total":
                    recs.append((ym, k, v, prelim, p.name))

    df = pd.DataFrame(recs, columns=["month", "country", "arrivals", "is_prelim", "source_file"])
    df["month"] = pd.to_datetime(df["month"])
    # foreign_total shows up in both tables, keep one
    df = df.drop_duplicates(["month", "country"], keep="first")
    return df


def parse_jnto():
    wb = openpyxl.load_workbook(RAW / "jnto" / "jnto_arrivals.xlsx", read_only=True, data_only=True)
    recs = []
    for name in wb.sheetnames:
        if not name.isdigit():
            continue
        year = int(name)
        rows = sheet_rows(wb[name])
        hdr = next(i for i, r in enumerate(rows) if any(norm(c) == "1月" for c in r))
        month_cols = {}
        for j, c in enumerate(rows[hdr]):
            m = re.fullmatch(r"(\d+)月", norm(c))
            if m:
                month_cols[j] = int(m.group(1))
        for r in rows[hdr + 1:]:
            label = norm(r[0])
            if label not in JNTO_JP:
                continue
            for j, month in month_cols.items():
                if j < len(r) and is_num(r[j]):
                    recs.append((f"{year}-{month:02d}-01", JNTO_JP[label], r[j]))
    df = pd.DataFrame(recs, columns=["month", "country", "jnto_arrivals"])
    df["month"] = pd.to_datetime(df["month"])
    return df.drop_duplicates(["month", "country"])


def parse_besttrack():
    # rsmc best track format, header lines start with 66666, data lines are fixed-ish width
    recs = []
    storm = None
    with open(RAW / "jma" / "bst_all.txt", encoding="ascii", errors="ignore") as f:
        for line in f:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "66666":
                storm = parts[1]
                continue
            ts = parts[0]
            yy = int(ts[:2])
            year = 1900 + yy if yy >= 51 else 2000 + yy
            if year < 2010:
                continue
            grade = int(parts[2])
            lat = int(parts[3]) / 10
            lon = int(parts[4]) / 10
            pressure = int(parts[5])
            wind = int(parts[6]) if len(parts) > 6 else 0  # knots, missing for weak systems
            recs.append((f"{year}-{ts[2:4]}-{ts[4:6]} {ts[6:8]}:00", storm, grade, lat, lon, pressure, wind))
    df = pd.DataFrame(recs, columns=["ts", "storm_id", "grade", "lat", "lon", "pressure", "wind_kt"])
    df["ts"] = pd.to_datetime(df["ts"])
    return df


def build_holidays(start=2010, end=2027):
    recs = []
    for country, code in HOLIDAY_CODES.items():
        hs = holidays.country_holidays(code, years=range(start, end + 1))
        for d, name in hs.items():
            recs.append((pd.Timestamp(d), country, name))
    return pd.DataFrame(recs, columns=["day", "country", "holiday_name"])


def run_sql(con):
    for p in sorted(SQL.glob("*.sql")):
        print("running", p.name)
        con.execute(p.read_text().replace("{{raw}}", RAW.as_posix()))


def main():
    PROC.mkdir(parents=True, exist_ok=True)
    oki = parse_okinawa()
    jnto = parse_jnto()
    bst = parse_besttrack()
    hol = build_holidays()
    print("okinawa rows", len(oki), oki["month"].min().date(), oki["month"].max().date())
    print("jnto rows", len(jnto), "typhoon points", len(bst), "holidays", len(hol))

    con = duckdb.connect(str(DB))
    con.execute("create or replace table stg_okinawa as select * from oki")
    con.execute("create or replace table stg_jnto as select * from jnto")
    con.execute("create or replace table stg_besttrack as select * from bst")
    con.execute("create or replace table stg_holidays as select * from hol")
    run_sql(con)
    n = con.execute("select count(*), min(month), max(month) from monthly").fetchone()
    print("monthly table", n)
    con.close()


if __name__ == "__main__":
    main()
