"""후보 선별표: 여러 후보를 같은 기준일·같은 목표 이익률로 계산해 「어떤 후보를 어떤 조건에서 견적 받을지」 순서를 정한다.

  python src/screen.py inputs/candidate_whisky.json inputs/candidate_beer.json [--sample] [--out outputs/screening]

후보마다 국내 경쟁제품 기준가와 목표 이익률로 역산한 현지 매입가 상한을 지금 입력가와 견주어 권고를 붙인다.
  견적 요청 우선: 지금 입력가로도 목표 이익 확보(가정)
  조건부 검토  : 매입가를 20% 안쪽으로 낮추면 확보
  후순위       : 20% 넘게 낮춰야 확보
  제외 검토    : 경쟁 가격대에서는 운임 0원 가정으로도 확보 불가
  보류         : 경쟁제품 가격이 없어 판단할 수 없음
모든 판단은 가정 시뮬레이션이며(입력가는 현지 소매가일 수 있고 운임·보험료·통관비는 0원) 견적을 받으면 다시 계산한다.
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main as agent  # noqa: E402

GRADES = ["견적 요청 우선", "조건부 검토", "후순위", "제외 검토", "보류"]


def cap(x) -> str:
    """매입가 상한은 리포트와 같이 내림으로 보여 준다(올림하면 실제보다 높게 보임)."""
    import math
    return f"{math.floor(x):,}" if x >= 100 else f"{math.floor(x * 100) / 100:,.2f}"


def money(x) -> str:
    return f"{x:,.0f}" if float(x) == int(x) else f"{x:,.2f}"
NEAR = -20.0  # 매입가를 이만큼(%) 안쪽으로 낮추면 되는 후보는 「조건부 검토」


def summarize(r: dict) -> dict:
    """리포트 결과 하나를 선별표 한 줄로 줄인다."""
    import report_html as rh
    inp, comp, buy = r["input"], r.get("competitors"), r.get("purchase") or {}
    names = list(r["costs"])
    main = names[0]
    m = float(r["assumptions"]["retail_margin"])
    price = float(inp["local_price"])
    cur = inp["currency"]

    def at_margin(name):
        rows = (buy.get(name) or {}).get("rows") or []
        return min(rows, key=lambda x: abs(x["margin"] - m)) if rows else None

    b_main, b_gen = at_margin(main), at_margin("일반세율") if "일반세율" in buy and main != "일반세율" else None
    vs = b_main["vs_now_pct"] if b_main and b_main["price_max"] else None
    if not comp:
        grade, why = "보류", "국내 경쟁제품 가격이 없어 판매가 기준을 정할 수 없다"
    elif not (b_main and b_main["price_max"]):
        grade, why = "제외 검토", "경쟁 가격대에서는 운임 0원으로 가정해도 목표 이익을 남길 수 없다"
    elif vs >= 0:
        grade, why = "견적 요청 우선", f"지금 입력가로도 목표 이익 {m * 100:g}%를 남긴다(상한보다 {vs:.0f}% 여유)"
    elif vs >= NEAR:
        grade, why = "조건부 검토", f"매입가를 {abs(vs):.0f}% 낮추면 목표 이익 {m * 100:g}%를 남긴다"
    else:
        grade, why = "후순위", f"매입가를 {abs(vs):.0f}% 낮춰야 목표 이익 {m * 100:g}%를 남긴다"

    nxt = []
    if b_main and b_main["price_max"] and grade in ("견적 요청 우선", "조건부 검토", "후순위"):
        nxt.append(f"수출자 견적 목표가 {cap(b_main['price_max'])}{cur} 이하({main} 기준)")
    if r["fta"].verdict != "적용 가능" and main == "협정세율":
        nxt.append("원산지증명서 발급 여부 확인" + (f"(없으면 일반세율 기준 상한 {cap(b_gen['price_max'])}{cur})" if b_gen and b_gen["price_max"] else ""))
    if not comp:
        nxt.append("국내 경쟁제품 3~5개 가격 조사")
    reqs = (r.get("evidence") or {}).get("requests") or []
    if comp and comp.get("stale"):
        nxt.append("경쟁제품 가격 다시 확인(오래됨)")
    p12 = ((r.get("trend") or {}).get("summary") or {}).get("periods", {}).get(12) if r.get("trend") else None
    market = (f"수입액 {p12['usd_pct']:+.0f}%·물량 {p12['kg_pct']:+.0f}%·단가 {p12['unit_pct']:+.0f}%" if p12 else "추이 없음")
    landed = float(r["costs"][main]["landed_cost"])
    return {
        "name": inp.get("product_name_ko") or inp["product_name"], "short": rh.short_name(inp.get("product_name_ko") or inp["product_name"]) or inp["product_name"][:20],
        "type": r["rule"].name_ko, "origin": rh.COUNTRY_NAMES.get(inp.get("origin_country") or "", inp.get("origin_country") or "미확인"),
        "price": price, "currency": cur, "kind": rh.KIND_NAMES.get(inp.get("price_kind") or "retail", "소매가"),
        "main": main, "rate": float(r["rates"][main]) * 100, "landed": landed,
        "ref": comp["ref"] if comp else None, "n_comp": comp["n_used"] if comp else 0, "comp_checked": (comp or {}).get("checked", ""),
        "margin_now": (comp["ref"] / landed - 1) * 100 if comp else None,
        "target": m * 100, "price_max": b_main["price_max"] if b_main else None, "vs_now": vs,
        "verdict": r["fta"].verdict, "requests": len(reqs), "market": market,
        "grade": grade, "why": why, "next": nxt, "as_of": r["as_of"], "sample": r["sample_mode"],
    }


def rank(rows: list) -> list:
    return sorted(rows, key=lambda x: (GRADES.index(x["grade"]), -(x["vs_now"] if x["vs_now"] is not None else -1e9)))


def build_html(rows: list) -> str:
    import report_html as rh
    e, w = rh.e, rh.w
    rows = rank(rows)
    as_of = max(x["as_of"] for x in rows)
    n_top = sum(1 for x in rows if x["grade"] == "견적 요청 우선")
    title = (f"후보 {len(rows)}건 중 {n_top}건 견적 요청 우선(가정)" if n_top else f"후보 {len(rows)}건 모두 지금 조건으로는 목표 이익 미달(가정)")
    best = rows[0]
    concl = (f"[가정 시뮬레이션] 같은 기준일({as_of})과 목표 이익률로 계산하면 「{best['short']}」가 가장 먼저 견적을 받아 볼 후보다. "
             f"{best['why']}. " + " ".join(f"「{x['short']}」는 {x['grade']}: {x['why']}." for x in rows[1:3]))
    head = ["순위", "후보", "현지 입력가", "도착 원가(원)", "국내 기준가(원)", "지금 이익률", "매입가 상한", "상한 대비", "FTA", "권고"]
    body = [[str(i + 1), f"{x['short']} ({x['type']}, {x['origin']})", f"{money(x['price'])} {x['currency']}({x['kind']})",
             w(x["landed"]), (w(x["ref"]) + f"({x['n_comp']}개)") if x["ref"] else "-",
             f"{x['margin_now']:.0f}%" if x["margin_now"] is not None else "-",
             f"{cap(x['price_max'])} {x['currency']}" if x["price_max"] else "-", f"{x['vs_now']:+.0f}%" if x["vs_now"] is not None else "-",
             x["verdict"], x["grade"]] for i, x in enumerate(rows)]
    detail = "".join(f"<li><b>{e(x['short'])} — {e(x['grade'])}.</b> {e(x['why'])}. 다음 할 일: {e(' / '.join(x['next']) or '없음')}. "
                     f"시장(최근 12개월): {e(x['market'])}. 제품 정보 추가 자료 {x['requests']}건.</li>" for x in rows)
    css_extra = "table.rt td,table.rt th{font-size:7.6pt}"
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{e(title)}</title><style>{rh.CSS}{css_extra}</style></head><body>'
            f'<section class="page"><p class="eyebrow">후보 선별표 · {e(as_of)}</p><h2>{e(title)}</h2>'
            f'<p class="lead">후보마다 국내 경쟁제품 판매가(중앙값)와 목표 이익률로 현지 매입가 상한을 거꾸로 계산하고, 지금 입력가와 견주어 견적을 받아 볼 순서를 정했다.</p>'
            f'<p class="concl"><b>결론</b>{e(concl)}</p>'
            f'<figure><figcaption>후보별 매입 조건 (매입가 상한·상한 대비는 주 세율 기준, 목표 이익률 {rows[0]["target"]:g}%)</figcaption>'
            f'{rh.tbl(head, body, hl=0, num_from=2, cls="compact")}'
            f'<p class="source">출처: 후보별 리포트와 같은 계산(관세청 관세환율정보·관세율표 2026·무역통계, 국내 경쟁제품은 사람이 조사한 판매가). '
            f'상한 대비 = 매입가 상한 ÷ 지금 입력가 - 1(양수면 지금 가격으로도 여유).</p></figure>'
            f'<h3>후보별 판단과 다음 할 일</h3><ol class="implication">{detail}</ol>'
            f'<div class="note"><p><b>권고 기준.</b> 견적 요청 우선 = 지금 입력가로도 목표 이익 확보, 조건부 검토 = 매입가를 20% 안쪽으로 낮추면 확보, '
            f'후순위 = 20% 넘게 낮춰야 확보, 제외 검토 = 경쟁 가격대에서 확보 불가, 보류 = 경쟁제품 가격 없음. '
            f'입력가는 현지 소매가일 수 있고 운임·보험료·통관비는 0원으로 둔 가정 시뮬레이션이므로, 견적을 받으면 같은 표로 다시 계산한다. '
            f'세액과 FTA 판정은 참고용이며 통관 때 관세사를 통해 확정한다.</p></div>'
            f'<div class="grow"></div><div class="pagefoot"><span>수입 후보 선별표 · {e(as_of)}</span><span class="num">1 / 1</span></div></section></body></html>')


def main(argv=None):
    ap = argparse.ArgumentParser(description="여러 후보를 같은 조건으로 계산해 견적 받을 순서와 조건을 정합니다.")
    ap.add_argument("inputs", nargs="+", help="후보 입력 JSON 파일들")
    ap.add_argument("--sample", action="store_true", help="저장된 API 응답으로 계산")
    ap.add_argument("--out", default="outputs/screening")
    a = ap.parse_args(argv)
    import fx
    import report_html as rh
    sample = a.sample or not fx.has_api_key()
    rows = []
    for p in a.inputs:
        inp = json.loads(Path(p).read_text(encoding="utf-8-sig"))
        try:
            rows.append(summarize(agent.build_result(inp, sample)))
        except (agent.AgentError, RuntimeError, ValueError) as ex:
            print(f"[건너뜀] {p}: {ex}", file=sys.stderr)
    if not rows:
        print("[중단] 계산된 후보가 없습니다.", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"screening_{date.today():%Y%m%d}"
    html = out / f"{stem}.html"
    html.write_text(build_html(rows), encoding="utf-8")
    pdf = out / f"{stem}.pdf"
    made = rh.html_to_pdf(html, pdf)
    with open(out / f"{stem}.csv", "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["순위", "후보", "주종", "원산지", "현지 입력가", "통화", "도착 원가", "국내 기준가", "기준가 제품 수", "지금 이익률(%)",
                     "목표 이익률(%)", "매입가 상한", "상한 대비(%)", "FTA 판정", "권고", "이유", "다음 할 일"])
        for i, x in enumerate(rank(rows)):
            wr.writerow([i + 1, x["name"], x["type"], x["origin"], x["price"], x["currency"], round(x["landed"]), round(x["ref"]) if x["ref"] else "",
                         x["n_comp"], round(x["margin_now"], 1) if x["margin_now"] is not None else "", x["target"],
                         round(x["price_max"], 2) if x["price_max"] else "", round(x["vs_now"], 1) if x["vs_now"] is not None else "",
                         x["verdict"], x["grade"], x["why"], " / ".join(x["next"])])
    for i, x in enumerate(rank(rows)):
        print(f"{i + 1}. {x['short']}: {x['grade']} - {x['why']}")
    print(f"후보 선별표: {pdf if made else html}" + (" (저장된 API 응답으로 계산)" if sample else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
