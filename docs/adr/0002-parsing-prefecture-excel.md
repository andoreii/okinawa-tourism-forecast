# 0002 parsing the prefecture excel files

Status: accepted

## Context
The Okinawa sheets are hand-formatted: merged headers, half-width katakana (`ｵｰｽﾄﾗﾘｱ`), full-width digits in sheet names (`４月（３表）`), and stray spaces/newlines in labels. Countries were added over the years, so the column positions move.

## Decision
- Normalise every cell with NFKC and strip all whitespace before comparing (`transform.norm`).
- Map columns by header name, not by position.
- The monthly figure is the first row labelled `月間`. Everything after it is YTD/YoY.
- Check that the parts add up. Each figure is rounded to 100 separately, so the tolerance is 200 for domestic+foreign=total and 1000 for the sum across countries.
- Preliminary (sokuhou) monthly reports have no country table (第３表). Those months only get domestic and foreign_total.
- foreign_total appears in both table 1 and table 3. Keep the first.
- JMA best track: header lines start with `66666`. Data lines are whitespace-split. Wind is missing for weak systems, so it's 0 there.
- Tests use cut-down copies of the real sheet layouts.
