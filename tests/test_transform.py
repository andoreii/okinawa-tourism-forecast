import pytest

from ingest import fiscal_year
from transform import norm, parse_table1, parse_table3


def test_norm_handles_halfwidth_and_fullwidth():
    assert norm("ｵｰｽﾄﾗﾘｱ") == "オーストラリア"
    assert norm("４月（３表）") == "4月(3表)"
    assert norm("月 間") == "月間"
    assert norm(None) == ""


def test_fiscal_year_from_filename():
    assert fiscal_year("h23d-nyuuiki.xlsx") == 2011
    assert fiscal_year("r7d-nyuuiki.xlsx") == 2025
    assert fiscal_year("r6d-nyuuiki2.xlsx") == 2024
    assert fiscal_year("r7-nyuuiki.xlsx") is None  # calendar year file, not fiscal


# cut-down copies of the real sheet layouts
TABLE1 = [
    ["第１表　入域観光客数", None, None, None, None],
    ["期間", None, "国内", "外国", "空路計"],
    ["月間", "令和7年4月", 882600, 620900, 261700],
    [None, "令和6年4月", 752300, 593400, 158900],
]

TABLE3 = [
    ["第３表　国籍別入域観光客数"] + [None] * 5,
    ["期間", None, "外国人総数", "台湾", "ｵｰｽﾄﾗﾘｱ", "その他"],
    ["月間", "令和7年4月", 261700, 96500, 2500, 162700],
    [None, "令和6年4月", 158900, 67700, 1400, 89800],
]


def test_parse_table1_takes_month_row():
    assert parse_table1(TABLE1) == {"domestic": 620900, "foreign_total": 261700}


def test_parse_table1_rejects_bad_totals():
    bad = [r[:] for r in TABLE1]
    bad[2][2] = 999999
    with pytest.raises(AssertionError):
        parse_table1(bad)


def test_parse_table3_maps_countries_by_header():
    out = parse_table3(TABLE3)
    assert out == {"foreign_total": 261700, "taiwan": 96500, "australia": 2500, "other": 162700}
