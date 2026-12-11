import re
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
UA = {"User-Agent": "Mozilla/5.0"}

OKINAWA_PAGE = "https://www.pref.okinawa.jp/shigoto/kankotokusan/1011671/1011816/1003287/1026300.html"
OKINAWA_FILES = "https://www.pref.okinawa.jp/_res/projects/default_project/_page_/001/026/300/"
JNTO_PAGE = "https://www.jnto.go.jp/statistics/data/visitors-statistics/"
JMA_BST = "https://www.jma.go.jp/jma/jma-eng/jma-center/rsmc-hp-pub-eg/Besttracks/bst_all.zip"

FRED_SERIES = ["DEXJPUS", "DEXKOUS", "DEXCHUS", "DEXTAUS", "DEXHKUS", "DEXTHUS",
               "DEXSIUS", "DEXMAUS", "DEXCAUS", "DEXUSUK", "DEXUSEU", "DEXUSAL"]

START_FY = 2011


def get(url, headers=UA):
    for i in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=60)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            print("  retry", i, url, e)
            time.sleep(2 + i * 3)
    raise RuntimeError("failed " + url)


def save(url, path, force=False, headers=UA):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        return path
    print("downloading", url)
    path.write_bytes(get(url, headers).content)
    time.sleep(0.5)
    return path


def fiscal_year(name):
    m = re.match(r"([hr])(\d+)d-", name)
    if not m:
        return None
    era, y = m.group(1), int(m.group(2))
    return y + 1988 if era == "h" else y + 2018


def ingest_okinawa(force=False):
    html = get(OKINAWA_PAGE).text
    names = sorted(set(re.findall(r"_page_/001/026/300/([^\"/]+\.xlsx?)", html)))
    out = RAW / "okinawa"

    fy_files = {}
    for n in names:
        fy = fiscal_year(n)
        if fy is not None and fy >= START_FY:
            fy_files[fy] = n
    for fy, n in sorted(fy_files.items()):
        save(OKINAWA_FILES + n, out / f"fy{fy}.xlsx", force)

    monthly = {}
    for n in names:
        m = re.match(r"r(\d+)-(\d+)geppou-(kakutei|sokuhou)\d*\.xlsx", n)
        if not m:
            continue
        year = int(m.group(1)) + 2018
        month = int(m.group(2))
        key = (year, month)
        if key not in monthly or m.group(3) == "kakutei":
            monthly[key] = (n, m.group(3))
    latest_fy = max(fy_files)
    for (year, month), (n, kind) in sorted(monthly.items()):
        fy = year if month >= 4 else year - 1
        if fy <= latest_fy:
            continue
        save(OKINAWA_FILES + n, out / f"monthly_{year}-{month:02d}_{kind}.xlsx", force)
    for p in out.glob("monthly_*_sokuhou.xlsx"):
        if p.with_name(p.name.replace("sokuhou", "kakutei")).exists():
            p.unlink()


def ingest_jnto(force=False):
    html = get(JNTO_PAGE).content.decode("utf-8")
    m = re.search(r'href="([^"]+\.xlsx)"[^>]*>[^<]*(?:<[^>]+>[^<]*){0,4}国籍/月別', html)
    if not m:
        raise RuntimeError("couldn't find jnto xlsx link, page layout changed?")
    url = requests.compat.urljoin(JNTO_PAGE, m.group(1))
    save(url, RAW / "jnto" / "jnto_arrivals.xlsx", force)


def ingest_fred(force=False):
    for sid in FRED_SERIES:
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2010-01-01"
        save(url, RAW / "fred" / f"{sid}.csv", force, headers=None)


def ingest_weather(force=False):
    end = date.today() - timedelta(days=7)
    url = ("https://archive-api.open-meteo.com/v1/archive?latitude=26.21&longitude=127.68"
           f"&start_date=2011-01-01&end_date={end}"
           "&daily=temperature_2m_mean,precipitation_sum,sunshine_duration,wind_speed_10m_max"
           "&timezone=Asia%2FTokyo&format=csv")
    save(url, RAW / "weather" / "naha_daily.csv", force)


def ingest_typhoons(force=False):
    p = save(JMA_BST, RAW / "jma" / "bst_all.zip", force)
    with zipfile.ZipFile(p) as z:
        z.extractall(RAW / "jma")


if __name__ == "__main__":
    import sys
    force = "--force" in sys.argv
    ingest_okinawa(force)
    ingest_jnto(force)
    ingest_fred(force)
    ingest_weather(force)
    ingest_typhoons(force)
    print("done")
