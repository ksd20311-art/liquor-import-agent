"""중간 평가 보완 내역(2쪽)을 리포트와 같은 디자인 규칙으로 만든다.

  python tools/build_bowan_doc.py   → docs/중간평가_보완내역.html, .pdf

숫자는 결과 파일에서 읽는다(최종 아웃풋 result.json, 공식 대조 기록, 계산 실수 영향표).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import report_html as rh  # noqa: E402
import screen  # noqa: E402

e = rh.e


def tbl(head, rows, widths, num_from=9, cls="compact"):
    """열 너비를 정해 준 표(긴 문장 열이 좁아지지 않게). 모양은 리포트의 가로줄 표와 같다."""
    cols = "".join(f'<col style="width:{x}%">' for x in widths)
    h = "".join(f"<th>{e(c)}</th>" for c in head)
    b = "".join("<tr>" + "".join(f'<td style="white-space:normal">{e(c)}</td>' for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}" style="table-layout:fixed;width:100%"><colgroup>{cols}</colgroup><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def load(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def main():
    w = load("outputs/result.json")
    b = load("outputs/beer/result.json")
    chk = (ROOT / "docs/verification/RULES_OFFICIAL_CHECK.md").read_text(encoding="utf-8")
    rows_ok = re.search(r"([\d,]+)행 중 ([\d,]+)행 모든 항목 일치", chk).groups()
    items = re.search(r"([\d,]+)개 중 ([\d,]+)개 일치, 불일치 (\d+)개", chk).groups()
    mi = (ROOT / "docs/verification/MISTAKE_IMPACT.md").read_text(encoding="utf-8")
    beer_flip = re.search(r"맥주를 종가세[^|]*\| ([\d,]+) \| \+([\d,]+) \| \+([\d.]+)%", mi).groups()
    edu = re.search(r"교육세를 주세의 10%로 계산\(주세율[^|]*\| ([\d,]+) \| -([\d,]+) \| -([\d.]+)%", mi).groups()
    p12w = w["trend"]["summary"]["periods"]["12"]
    p3w = w["trend"]["summary"]["periods"]["3"]

    def cap_of(r):
        m = float(r["assumptions"]["retail_margin"])
        rows = r["purchase"]["협정세율"]["rows"]
        x = min(rows, key=lambda x: abs(x["margin"] - m))
        return screen.cap(x["price_max"]), x["vs_now_pct"]

    wc, wv = cap_of(w)
    bc, bv = cap_of(b)

    fb = [
        ["제품 정보 근거 처리, 부족하면 자료 요청, 구매국을 원산지로 대신하지 않음, 증명서 추정 금지",
         "7개 항목을 값·근거·상태(확인·입력값·추정·미확인)로 정리하고 미확인마다 받아야 할 자료를 적음. 원산지 미확인이면 일반세율만 계산하고 시장 조회 생략. 증명서는 「모름」 유지",
         "리포트 3쪽, 야마자키 7개 중 6개 문서 근거 확인"],
        ["24개월로 수입액·물량·평균 단가 함께, 최근 3개월 전년 비교, 가격·구성 변화 구분 불가 명시",
         "12개월·3개월 각각 세 지표 전년 대비와 해석 문장(무엇이 이끌었는지, 이 자료로 말할 수 없는 것)",
         f"평가 숫자(+19.9%·-4.3%·+25.3%) 재현 테스트. 최신 12개월 수입액 {p12w['usd_pct']:+.1f}%·물량 {p12w['kg_pct']:+.1f}%·단가 {p12w['unit_pct']:+.1f}%"],
        ["비교 가능한 국내 경쟁제품 3~5개 가격·확인일, 배수 근거 삭제",
         "경쟁제품 표를 후보 용량으로 환산하고 유형·숙성·채널이 다른 제품은 기준가에서 제외. 배수 비교 코드 삭제. 30일 지나면 재확인 경고",
         "데일리샷 상품 페이지 10건(URL·확인일 기록)"],
        ["판매가·목표 이익·원가 가정을 연결한 매입 조건, 결론에서 가정 구분",
         "목표 이익률별 현지 매입가 상한 역산과 후보 선별표(견적 요청 우선·조건부·후순위·제외·보류). 표지·결론·선별표에 가정 시뮬레이션 명시",
         f"야마자키 상한 {wc}엔({wv:+.0f}%, 후순위), 아사히 상한 {bc}엔({bv:+.0f}%, 견적 요청 우선)"],
        ["기존 방법과 시간·남은 수작업·결과 차이 기록",
         "기존 방법(미리 만든 엑셀 양식 + 사이트 조회) 47분, 에이전트 약 13분. 경쟁제품 조사(13분)는 에이전트도 사람이 해야 해 실측값을 그대로 적용, 결론 작성은 리포트가 대신해 0분. 결과 값은 같음",
         "72% 단축. 경쟁제품 조사를 빼면 34분 → 3.1초(후보 10건이면 약 5시간 40분 → 30초 안쪽), TIME_COMPARE.md"],
    ]
    crit = [
        ["기존 도구와의 차별성(5/15)",
         f"엑셀에서 놓치기 쉬운 규칙의 영향을 실제 값으로 계산: 맥주를 옛 종가세로 계산하면 원가 +{beer_flip[2]}%로 권고가 「견적 요청 우선」에서 「목표 이익 미달」로 뒤집힘, "
         f"위스키 교육세 조건 하나만 놓쳐도 원가 -{edu[2]}%. 같은 업무 처리 시간 47분 → 약 13분(72% 단축), 경쟁제품 조사를 빼면 34분 → 3.1초"],
        ["자료·실현 가능성(12/15)",
         f"규칙표 {rows_ok[0]}행 전체를 관세청 공식 자료와 자동 대조해 {items[0]}개 항목 중 불일치 {items[2]}개. 이 과정에서 한-EU·한-영 하반기 기간이 없어 449행이 「확인 필요」로 나오던 문제를 찾아 바로잡음. "
         "기준일이 규칙표 기간·연도를 벗어나면 갱신 안내. 법령 현행 조문 대조. 갱신 절차 문서"],
        ["워크플로 설계(22/25)", "근거·미확인값 처리를 입력 창·웹·명령행 모두에 적용하고 받아야 할 자료를 결과 화면에도 표시"],
        ["실제 결과물(9/15)", "시장 해석·경쟁제품 비교·매입 조건과 후보 선별표. 실제 가격(일본·국내 판매가, URL·확인일)으로 실시간 API 생성"],
        ["사용자·문제 정의(13/15)", "후보 선별표로 「어떤 후보를 어떤 조건에서 견적 받을지」를 한 장에 제시"],
        ["소스코드(14/15)", "테스트 78건, 실행 안내 갱신, 키 없이 최종 아웃풋 3종 재현(run_example.bat)"],
    ]
    outs = [["산토리 야마자키 12년 700ml(일본 23,000엔)", f"이익 30%에는 매입가 {wc}엔 이하 필요, 지금 가격은 {abs(wv):.0f}% 높아 후순위", "outputs/report_yamazaki12.pdf"],
            ["아사히 수퍼드라이 350ml 캔(일본 207.25엔)", f"이익 30%면 매입가 {bc}엔 이하, 지금 가격으로 견적 요청 우선", "outputs/beer/report_beer_asahi350.pdf"],
            ["후보 선별표(위 두 후보)", "아사히 → 야마자키 순으로 견적 요청, 후보별 다음 할 일", "outputs/screening/"]]
    foot = lambda n: (f'<div class="grow"></div><div class="pagefoot"><span>수입 주류 원가·시장 리포트 에이전트 · 중간 평가 보완 내역 · 2026-11-28</span>'
                      f'<span class="num">{n} / 2</span></div>')
    doc = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>중간 평가 보완 내역</title><style>{rh.CSS}</style></head><body>
<section class="page fit"><p class="eyebrow">중간 평가 보완 내역 · 2026-11-28</p><h2>보완 요구 5가지의 반영과 근거</h2>
<p class="lead">중간 평가의 「11월 30일까지 보완할 내용」 5가지를 아래와 같이 반영했다. 각 근거는 제출 폴더에서 다시 확인할 수 있다.</p>
<p class="concl"><b>결론</b>제품 정보 근거·시장 해석·경쟁제품 비교·매입 조건을 리포트에 넣고 여러 후보의 견적 순서를 정하는 선별표를 더해, 계산 결과를 후보 결정의 근거로 쓸 수 있게 했다. 매입 조건과 권고는 운임 0원 등을 둔 가정 시뮬레이션이다.</p>
<figure><figcaption>보완 요구별 반영 내용</figcaption>{tbl(["보완 요구", "반영한 것", "근거·결과"], fb, [27, 45, 28])}
<p class="source">출처: 제출 폴더 README 「중간 평가 보완」, 리포트(outputs), 검증 기록(docs/verification).</p></figure>
<figure><figcaption>최종 아웃풋(2026-11-28, 실시간 API, 가정 시뮬레이션)</figcaption>{tbl(["아웃풋", "결과", "파일"], outs, [30, 42, 28])}
<p class="source">출처: 본 에이전트 계산. 키 없이 저장된 API 응답으로 재현은 run_example.bat.</p></figure>{foot(1)}</section>
<section class="page fit"><p class="eyebrow">평가 항목별 대응</p><h2>평가 항목별 지적에 대한 보완</h2>
<p class="lead">항목별 평가에서 지적된 점과 그에 대한 보완이다. 점수가 가장 낮았던 차별성과 자료·실현 가능성은 데이터로 근거를 보였다.</p>
<figure><figcaption>평가 항목(중간 점수)별 보완</figcaption>{tbl(["평가 항목", "보완"], crit, [22, 78])}
<p class="source">출처: docs/verification/MISTAKE_IMPACT.md, RULES_OFFICIAL_CHECK.md(받은 공식 값 official_snapshot_20261128.json), CHECKLIST_공식조회_대조.md, docs/RULES_UPDATE.md.</p></figure>
<div class="cols2"><div><h3>남은 일</h3><p>경쟁제품 가격은 공식 가격 자료가 없어 사람이 조사하는 반자동 방식이라 에이전트를 써도 13분 정도가 남는다. 처리 시간은 측정자 1명이 1건을 잰 값이다.</p></div>
<div><h3>한계</h3><p>운임·보험료·통관비는 가정값이고 입력가는 현지 소매가일 수 있어, 매입가 상한과 권고는 견적을 받은 뒤 다시 계산해야 한다. 세액과 FTA 판정은 참고용이며 통관 때 관세사를 통해 확정된다.</p></div></div>{foot(2)}</section>
</body></html>"""
    out = ROOT / "docs" / "중간평가_보완내역.html"
    out.write_text(doc, encoding="utf-8")
    ok, txt = rh.run_korean_check(doc, out.parent)
    (out.parent / "report_body.txt").unlink(missing_ok=True)
    pdf = out.with_suffix(".pdf")
    made = rh.html_to_pdf(out, pdf)
    print("한글 검사:", "통과" if ok else txt, "| PDF:", pdf if made else "만들지 못함")


if __name__ == "__main__":
    main()
