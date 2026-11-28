"""엑셀로 직접 계산할 때 놓치기 쉬운 규칙이 원가와 판단을 얼마나 바꾸는지 실제 값으로 계산한다(중간 평가 2번 「차별성」 근거).

  python tools/mistake_impact.py      → docs/verification/MISTAKE_IMPACT.md

최종 아웃풋 2개(야마자키 12년, 아사히 350ml)의 입력과 저장된 API 응답(샘플 모드)으로, 규칙을 하나씩 틀리게 적용한 원가를
에이전트의 원가와 견준다. 에이전트는 이 규칙들을 코드와 규칙표(공식 전수 대조 완료)로 고정해 매번 같은 방식으로 계산한다.
"""
import csv
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import main as agent  # noqa: E402
import screen  # noqa: E402

D = Decimal


def landed(taxable, customs_rate, liq=None, liq_base_with_customs=True, edu=D("0.3"), vat_base_full=True, specific=None):
    customs = taxable * customs_rate
    if specific is not None:
        liquor = specific
    else:
        liquor = (taxable + customs if liq_base_with_customs else taxable) * liq
    edu_tax = liquor * edu
    vat = (taxable + customs + liquor + edu_tax if vat_base_full else taxable + customs) * D("0.1")
    return taxable + customs + liquor + edu_tax + vat


def fx_weeks_before(cur: str, week_start: str, n: int):
    """data/fx_history.csv에서 n주 전 같은 통화의 과세환율."""
    rows = [r for r in csv.DictReader(open(ROOT / "data" / "fx_history.csv", encoding="utf-8-sig")) if r["currency"] == cur]
    weeks = sorted({r["week_start"] for r in rows})
    target = date.fromisoformat(week_start).toordinal() - 7 * n
    best = min(weeks, key=lambda w: abs(date.fromisoformat(w).toordinal() - target)) if weeks else None
    r = next((r for r in rows if r["week_start"] == best), None)
    return (D(r["krw_per_unit"]), best) if r else (None, None)


def main():
    lines = ["# 엑셀로 직접 계산할 때 놓치기 쉬운 규칙과 그 영향", "",
             "`python tools/mistake_impact.py`가 최종 아웃풋 2개의 입력과 저장된 API 응답으로 계산한 표다. 각 줄은 규칙 하나만 틀리게 적용했을 때의 결과다.",
             "에이전트는 이 규칙들을 코드와 세율 규칙표(관세청 공식 자료와 1,060행 전수 대조 완료)로 고정해 후보마다 같은 방식으로 계산한다.", ""]

    # 위스키(종가세)
    w_in = json.loads((ROOT / "inputs" / "candidate_whisky.json").read_text(encoding="utf-8"))
    rw = agent.build_result(w_in, sample=True)
    c = rw["costs"]["협정세율"]
    tv, rate = D(c["taxable_value"]), D(str(rw["rates"]["협정세율"]))
    base = landed(tv, rate, D("0.72"))
    old_fx, old_week = fx_weeks_before("JPY", rw["fx"]["week_start"], 4)
    sw = screen.summarize(rw)
    ref = D(str(sw["ref"]))
    rows = [
        ("교육세를 주세의 10%로 계산(주세율 70% 초과 주류는 30%라는 조건 누락)", landed(tv, rate, D("0.72"), edu=D("0.1"))),
        ("주세 과세표준에서 관세를 뺌(주세 = 과세가격 × 72%로 계산)", landed(tv, rate, D("0.72"), liq_base_with_customs=False)),
        ("부가세 과세표준에서 주세·교육세를 뺌", landed(tv, rate, D("0.72"), vat_base_full=False)),
        ("원산지증명서를 확인하지 않고 협정세율을 적용했는데 실제로는 증명서가 없음(실제 원가 = 일반세율)", D(rw["costs"]["일반세율"]["landed_cost"])),
    ]
    if old_fx:
        rows.append((f"과세환율을 갱신하지 않고 4주 전 값({old_week} 주간 {old_fx}원/엔)을 씀",
                     landed(D(str(w_in["local_price"])) * old_fx, rate, D("0.72"))))
    lines += [f"## 야마자키 12년 700ml (일본 {screen.money(float(w_in['local_price']))}엔, 협정세율 {float(rate) * 100:g}% 기준 에이전트 원가 {agent.won(base):,}원)", "",
              "| 틀리게 적용한 규칙 | 틀린 원가(원) | 차이(원) | 차이(%) | 판단에 미치는 영향 |", "|---|---|---|---|---|"]
    for label, v in rows:
        diff = v - base
        margin_wrong = (ref / v - 1) * 100
        lines.append(f"| {label} | {agent.won(v):,} | {'+' if diff >= 0 else '-'}{abs(agent.won(diff)):,} | {float(diff / base * 100):+.1f}% | "
                     f"국내 기준가 {agent.won(ref):,}원 대비 이익률 {float(margin_wrong):.0f}%로 보임(바른 값 {float((ref / base - 1) * 100):.0f}%) |")

    # 맥주(종량세)
    b_in = json.loads((ROOT / "inputs" / "candidate_beer.json").read_text(encoding="utf-8"))
    rb = agent.build_result(b_in, sample=True)
    cb = rb["costs"]["협정세율"]
    tvb, rateb = D(cb["taxable_value"]), D(str(rb["rates"]["협정세율"]))
    spec = D("885.7") * D(str(b_in["volume_ml"])) / 1000
    baseb = landed(tvb, rateb, specific=spec)
    sb = screen.summarize(rb)
    refb = D(str(sb["ref"]))
    brow = [("맥주를 종가세(옛 방식, 주세율 72%)로 계산(2020년 종량세 전환 누락)", landed(tvb, rateb, D("0.72"))),
            ("맥주 교육세를 주세의 10%로 계산(맥주는 30%)", landed(tvb, rateb, specific=spec, edu=D("0.1"))),
            ("원산지증명서 없이 협정세율 적용(실제 원가 = 일반세율)", D(rb["costs"]["일반세율"]["landed_cost"]))]
    lines += ["", f"## 아사히 수퍼드라이 350ml 캔 (일본 {b_in['local_price']}엔, 협정세율 {float(rateb) * 100:g}% 기준 에이전트 원가 {agent.won(baseb):,}원)", "",
              "| 틀리게 적용한 규칙 | 틀린 원가(원) | 차이(원) | 차이(%) | 판단에 미치는 영향 |", "|---|---|---|---|---|"]
    for label, v in brow:
        diff = v - baseb
        mw = (refb / v - 1) * 100
        verdict = "검토 가능" if mw >= float(sb["target"]) else "목표 이익 미달"
        lines.append(f"| {label} | {agent.won(v):,} | {'+' if diff >= 0 else '-'}{abs(agent.won(diff)):,} | {float(diff / baseb * 100):+.1f}% | "
                     f"이익률 {float(mw):.0f}%로 보여 「{verdict}」(바른 값 {float((refb / baseb - 1) * 100):.0f}%, 「{sb['grade']}」) |")

    # 시장·가격 판단
    p12 = rw["trend"]["summary"]["periods"][12]
    lines += ["", "## 시장·가격 판단에서 놓치기 쉬운 것", "",
              "| 놓치기 쉬운 것 | 에이전트가 하는 것 |", "|---|---|",
              f"| 수입액 증가({p12['usd_pct']:+.1f}%)만 보고 수요가 늘었다고 판단 | 물량({p12['kg_pct']:+.1f}%)과 평균 단가({p12['unit_pct']:+.1f}%)를 함께 보고, 최근 3개월도 전년과 비교한 뒤 「수입액 증가만으로 수요 증가로 볼 수 없다」, 「가격 인상과 구성 변화는 구분할 수 없다」를 적는다 |",
              "| 현지 소매가를 품목 평균 수입단가와 나눈 배수로 가격 경쟁력 판단 | 그런 비교를 하지 않고, 용량·유형·숙성·판매채널이 비교 가능한 국내 경쟁제품 가격으로 판단한다 |",
              "| 원산지를 모르면 구매국을 원산지로 가정 | 「미확인」으로 두고 일반세율로만 계산하며, 받아야 할 자료(라벨의 원산지 표기 등)를 요청한다 |",
              "| 지난 관세율표의 협정세율을 그대로 사용 | 기준일이 규칙표의 적용 기간·연도를 벗어나면 「확인 필요」로 두고 규칙표 갱신을 안내한다 |", "",
              "이 표는 엑셀 계산이 반드시 틀린다는 뜻이 아니라, 사람이 매번 지켜야 하는 규칙을 에이전트가 대신 고정해 둔다는 근거다. "
              "엑셀·사람과의 처리 시간 비교는 `TIME_COMPARE.md`에 기록한다."]
    out = ROOT / "docs" / "verification" / "MISTAKE_IMPACT.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[5:20]))
    print(f"→ {out}")


if __name__ == "__main__":
    main()
