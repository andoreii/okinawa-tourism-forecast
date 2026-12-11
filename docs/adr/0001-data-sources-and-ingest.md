# 0001 data sources and ingest quirks

Status: accepted

## Context
Every source has some quirk that breaks a naive download. Code lives in `src/ingest.py`.

## Decision
- **Okinawa prefecture**: use the fiscal-year compilations (`hXXd-nyuuiki.xlsx`, `rXd-nyuuiki.xlsx`). They have one sheet per month with the country table. The calendar-year files only have YTD totals by country. Start at FY2011, because that file covers Jan-Mar 2012 and we want data from 2012.
- Filenames use Japanese eras: Heisei year + 1988, Reiwa year + 2018.
- The current fiscal year only exists as monthly reports. Prefer kakutei (final) over sokuhou (preliminary). Delete a local sokuhou file once its kakutei version is downloaded.
- **JNTO**: requests guesses latin-1 for the page, which breaks the kanji. Decode as utf-8. The xlsx link is found by the anchor text `国籍/月別`, which sits right after the href.
- **FRED**: one request per series (the combined csv times out). Use the default requests User-Agent, because FRED hangs on browser-looking UAs. Some H.10 series are quoted USD per unit (UK, EU, AL), not units per USD. No API key needed.
- **Weather**: Open-Meteo archive instead of JMA, because JMA's download page is a manual form. The archive lags a few days, so request up to today - 7.
- No API keys anywhere, so `.env.example` only documents that.
