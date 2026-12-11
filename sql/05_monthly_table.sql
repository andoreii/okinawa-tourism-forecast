-- final month x country table. covid window = border closure / heavy restriction period
create or replace table monthly as
select a.month::date as month,
       a.country,
       a.arrivals,
       a.is_prelim,
       j.jnto_arrivals,
       f.jpy_per_unit,
       w.temp_mean, w.precip_mm, w.sunshine_h, w.heavy_rain_days,
       t.typhoon_count, t.typhoon_max_wind_kt, t.typhoon_hours, t.typhoon_flag,
       coalesce(h.holiday_days, 0) as holiday_days,
       coalesce(hj.jp_holiday_days, 0) as jp_holiday_days,
       (a.month between date '2020-04-01' and date '2022-12-01')::int as covid
from stg_okinawa a
left join stg_jnto j on j.month = a.month and j.country = a.country
left join fx_country f on f.month = a.month and f.country = a.country
left join weather_monthly w on w.month = a.month
left join typhoon_monthly t on t.month = a.month
left join holidays_monthly h on h.month = a.month and h.country = a.country
left join holidays_monthly_jp hj on hj.month = a.month
where a.arrivals is not null
order by a.country, a.month;
