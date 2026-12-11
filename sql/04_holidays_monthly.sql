create or replace table holidays_monthly as
select date_trunc('month', day)::date as month, country, count(distinct day) as holiday_days
from stg_holidays
group by 1, 2;

create or replace table holidays_monthly_jp as
select month, holiday_days as jp_holiday_days from holidays_monthly where country = 'domestic';
