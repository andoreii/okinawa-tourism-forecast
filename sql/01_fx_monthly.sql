-- daily H.10 rates -> monthly avg JPY per 1 unit of each origin currency
create or replace table fx_daily as
select observation_date as day, 'DEX' || split_part(split_part(filename, 'DEX', 2), '.', 1) as series,
       try_cast(value as double) as rate
from read_csv('{{raw}}/fred/DEX*.csv', filename = true, header = true,
              columns = {'observation_date': 'DATE', 'value': 'VARCHAR'})
where try_cast(value as double) is not null;  -- holidays are blank

create or replace table fx_monthly_series as
select date_trunc('month', day) as month, series, avg(rate) as rate
from fx_daily group by 1, 2;

create or replace table fx_monthly as
with w as (
    pivot fx_monthly_series on series using first(rate) group by month
)
select month,
       DEXJPUS as jpy_usd,
       DEXJPUS / DEXTAUS as jpy_twd,
       DEXJPUS / DEXKOUS as jpy_krw,
       DEXJPUS / DEXCHUS as jpy_cny,
       DEXJPUS / DEXHKUS as jpy_hkd,
       DEXJPUS / DEXTHUS as jpy_thb,
       DEXJPUS / DEXSIUS as jpy_sgd,
       DEXJPUS / DEXMAUS as jpy_myr,
       DEXJPUS / DEXCAUS as jpy_cad,
       -- these three are quoted usd per unit, so multiply
       DEXJPUS * DEXUSUK as jpy_gbp,
       DEXJPUS * DEXUSEU as jpy_eur,
       DEXJPUS * DEXUSAL as jpy_aud
from w;

-- long form keyed by country. indonesia + other have no clean series, fall back to usd
create or replace table fx_country as
with m as (
    select * from (values
        ('taiwan', 'jpy_twd'), ('korea', 'jpy_krw'), ('china', 'jpy_cny'), ('hong_kong', 'jpy_hkd'),
        ('usa', 'jpy_usd'), ('canada', 'jpy_cad'), ('uk', 'jpy_gbp'), ('france', 'jpy_eur'),
        ('thailand', 'jpy_thb'), ('singapore', 'jpy_sgd'), ('malaysia', 'jpy_myr'),
        ('indonesia', 'jpy_usd'), ('australia', 'jpy_aud'), ('other', 'jpy_usd')
    ) t(country, fx_col)
),
l as (unpivot fx_monthly on columns(* exclude (month)) into name fx_col value jpy_per_unit)
select l.month, m.country, l.jpy_per_unit
from l join m using (fx_col);
