# 0006 typhoon, weather, holiday, covid definitions

Status: accepted

## Decision
- **Typhoons**: best-track points with grade 3-5 (tropical storm or stronger) within 300km of Naha (26.21N 127.68E), by haversine. `typhoon_hours` = points x 6, since the points are 6-hourly.
- **Weather**: Open-Meteo csv has 2 metadata lines + a blank line before the header (`skip = 3`). Monthly mean temp, total rain, sunshine hours, days with >= 20mm rain.
- **Holidays**: public holiday days per origin country per month, from the `holidays` package. Weekends aren't counted. Domestic uses Japan.
- **Covid**: 2020-04 to 2022-12, the border closure / heavy restriction period.
- **Seasonal index (EDA)**: month mean / average month, so 1 = average month.
