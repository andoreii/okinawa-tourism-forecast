-- origin-country public holiday days per month (weekends not counted, holidays lib only)
create or replace table holidays_monthly as
select date_trunc('month', day)::date as month, country, count(distinct day) as holiday_days
from stg_holidays
group by 1, 2;

-- lunar new year / golden week etc show up as clusters, also keep a flag for "long break" months
create or replace table holidays_monthly_jp as
select month, holiday_days as jp_holiday_days from holidays_monthly where country = 'domestic';
