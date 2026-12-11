-- storm track points within 300km of naha (26.21N 127.68E). grade >= 3 = tropical storm or stronger
create or replace table typhoon_points as
select *,
       2 * 6371 * asin(sqrt(
           pow(sin(radians(lat - 26.21) / 2), 2) +
           cos(radians(26.21)) * cos(radians(lat)) * pow(sin(radians(lon - 127.68) / 2), 2)
       )) as dist_km
from stg_besttrack
where grade between 3 and 5;

create or replace table typhoon_monthly as
with months as (
    select unnest(generate_series(date '2010-01-01',
                  (select date_trunc('month', max(ts)) from stg_besttrack)::date,
                  interval 1 month)) as month
),
near as (
    select date_trunc('month', ts) as month,
           count(distinct storm_id) as n_storms,
           max(wind_kt) as max_wind_kt,
           -- 6-hourly points, so this is roughly storm-hours / 6
           count(*) as n_points
    from typhoon_points where dist_km <= 300
    group by 1
)
select m.month::date as month,
       coalesce(n_storms, 0) as typhoon_count,
       coalesce(max_wind_kt, 0) as typhoon_max_wind_kt,
       coalesce(n_points, 0) * 6 as typhoon_hours,
       (coalesce(n_storms, 0) > 0)::int as typhoon_flag
from months m left join near n on m.month = n.month;
