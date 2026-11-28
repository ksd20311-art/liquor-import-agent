"""세율 규칙표의 적용 기간 판정과 공식 대조 도구(중간 평가 4번 「세율표 적용기간 확인과 갱신·검증 방법」 보완)."""
import csv
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import fta  # noqa: E402
import verify_rules_official as vro  # noqa: E402

RULES = fta.load_fta_rules()


def test_no_rule_row_is_expired_on_build_date_and_eu_uk_periods_extended():
    """관세율표 파일에 2026-06-30까지만 있던 한-EU·한-영 협정세율(449행)을 공식 화면으로 확인해 기간을 이어 붙였다."""
    assert len(RULES) == 1060 and not any(r["status"] == "period_ended" for r in RULES)
    assert {r["period"] for r in RULES if r["agreement"] == "한-EU"} == {"20260101~20270630"}
    assert {r["period"] for r in RULES if r["agreement"] == "한-영"} == {"20260101~20261231"}


def test_eu_wine_is_applicable_again_with_documents():
    v = fta.judge("FR", "FR", "wine", 2026, "예", "예", RULES, hs_code="2204211000", on=date(2026, 11, 28))
    assert v.verdict == fta.APPLICABLE and v.preferential_rate == 0 and v.period == "20260101~20270630"


def test_rule_table_year_and_period_are_checked_against_the_report_date():
    v = fta.judge("FR", "FR", "wine", 2026, "예", "예", RULES, hs_code="2204211000", on=date(2027, 2, 1))
    assert v.verdict == fta.CHECK and "2027년" in v.reason and "RULES_UPDATE" in v.reason  # 해가 바뀌면 규칙표 갱신 안내
    row = dict(next(r for r in RULES if r["origin"] == "JP" and r["hs_code"] == "2208309000"), period="20260101~20260630")
    v2 = fta.judge("JP", "JP", "whisky", 2026, "예", "예", [row], hs_code="2208309000", on=date(2026, 9, 1))
    assert v2.verdict == fta.CHECK and "끝났다" in v2.reason
    v3 = fta.judge("JP", "JP", "whisky", 2026, "예", "예", [row], hs_code="2208309000", on=date(2026, 3, 1))
    assert v3.verdict == fta.APPLICABLE


def test_official_check_record_says_all_rows_match():
    md = (ROOT / "docs" / "verification" / "RULES_OFFICIAL_CHECK.md").read_text(encoding="utf-8")
    assert "1,060행 중 1,060행 모든 항목 일치" in md and "불일치 0개" in md and "| 2208907000 | 데낄라 |" in md
    assert fta.last_official_check()  # 스냅숏 파일이 있어 리포트에 대조일을 적는다


def test_main_rates_parser_reads_escaped_period_cells():
    html = ('<tr><td><input type="hidden" name="x" value="1"/><a href="#">2208</a></td><td><a>30</a></td><td><a>9000</a></td>'
            '<td><a>기타</a></td><td><a>30%</a></td><td><a>30%</a></td><td><a></a></td><td><a>8%</a></td>'
            '<td><a>0% -&lt;br /&gt;(2026-01-01 ~&lt;br /&gt;2026-06-30) &lt;br /&gt;0% -&lt;br /&gt;(2026-07-01 ~&lt;br /&gt;2027-06-30) </a></td></tr>')
    assert vro.parse_main_rates(html) == {"2208309000": [(0.0, "20260101", "20260630"), (0.0, "20260701", "20270630")]}


def test_tax_rules_match_current_law_checked_on_official_site():
    """주세법 제8조(탁주 1kL당 44,400원, 맥주 885,700원, 증류주 72%, 약주·과실주·청주 30%), 교육세법(맥주·70% 초과 30%, 탁주 제외)."""
    t = {r["liquor_type"]: r for r in csv.DictReader(open(ROOT / "config" / "tax_rules.csv", encoding="utf-8-sig"))}
    assert t["beer"]["specific_tax_per_liter"] == "885.7" and t["beer"]["edu_tax_ratio"] == "0.30"
    assert t["takju"]["specific_tax_per_liter"] == "44.4" and t["takju"]["edu_tax_ratio"] == "0"
    assert all(t[k]["liquor_tax_rate"] == "0.72" for k in ("whisky", "brandy", "rum", "gin", "vodka", "tequila"))
    assert all(t[k]["liquor_tax_rate"] == "0.30" for k in ("wine", "sake"))
