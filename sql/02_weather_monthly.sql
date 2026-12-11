-- open-meteo csv has 2 metadata lines + blank line before the real header
create or replace table weather_daily as
select * from read_csv('{{raw}}/weather/naha_daily.csv', skip = 3, header = true,
    columns = {'day': 'DATE', 'temp': 'DOUBLE', 'precip_mm': 'DOUBLE', 'sunshine_s': 'DOUBLE', 'wind_max_kmh': 'DOUBLE'});

create or replace table weather_monthly as
select date_trunc('month', day) as month,
       avg(temp) as temp_mean,
       sum(precip_mm) as precip_mm,
       sum(sunshine_s) / 3600 as sunshine_h,
       count(*) filter (where precip_mm >= 20) as heavy_rain_days,
       count(*) as n_days
from weather_daily
group by 1;
