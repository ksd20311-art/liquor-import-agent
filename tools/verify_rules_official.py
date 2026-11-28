"""세율 규칙표를 관세청 공식 자료와 자동으로 대조한다(규칙표를 새로 만든 뒤 매번 실행).

  python tools/verify_rules_official.py [기준일 YYYYMMDD]

대조하는 공식 자료(모두 공개 화면, 키 필요 없음):
  1) 관세법령정보포털 「관세이력 조회」: 품목번호별 세율 구분(A 기본, C WTO, F 국제협력, F○○1 FTA)과 세율, 적용 시작·만료일
  2) 관세법령정보포털 「국내주요세율」: 한-EU 협정세율의 다음 기간(2026-07-01~2027-06-30) 값. 1)에는 2026-06-30까지만 있다
  3) 관세청 FTA 포털 「FTA 수입세율 조회」 연도별 협정세율: 한-영 협정세율(2027년 이후)
대조 항목: 규칙표의 일반세율·협정세율·적용 기간(config/fta_rules.csv 1,060행)과 주종별 일반세율(config/tax_rules.csv).
결과: docs/verification/RULES_OFFICIAL_CHECK.md(사람이 읽는 표)와 같은 폴더의 official_snapshot_기준일.json(받은 공식 값).
불일치가 하나라도 있으면 종료 코드 1을 돌려준다.
"""
import csv
import html as html_lib
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIP = "https://unipass.customs.go.kr/clip/hsinfosrch"
FTA = "https://www.customs.go.kr/ftaportalkor/ad/ftaCnvn/txrtCategoryAllYearView.do"
UA = {"User-Agent": "Mozilla/5.0 (liquor-import-agent rule check)"}


def _post(url, fields):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode("utf-8"),
                                 headers=dict(UA, **{"Content-Type": "application/x-www-form-urlencoded"}))
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def tariff_history(hs: str) -> list:
    """관세이력 조회: [{code, rate, start, end, name}]"""
    j = json.loads(_post(f"{CLIP}/retrieveTrifHistSrchLst.do", {
        "hsSgn": hs, "prlstNm": "", "trrtTpcd": "", "chkIclnHist": "", "srchHsSgn": hs, "srchChkIclnHist": "",
        "srchPrlstNm": "", "srchTrrtTpcd": "", "srchTrrtTpcdDtl": "", "pageIndex": "1", "recordCountPerPage": "200", "pageUnit": "200"}))
    return [{"code": x["trrtTpcd"], "rate": float(x["trrt"]) if x.get("trrt") not in (None, "") else None,
             "start": x["hsSgnAplyStrtDt"], "end": x["hsSgnAplyEndDt"], "name": x.get("korePrlstNm") or ""} for x in j["trifHistLst"]]


def main_rates_eu_next(heading: str, year: str) -> dict:
    """국내주요세율 표에서 한-EU 세율의 기간별 값: {hs10: [(rate, start, end), ...]}"""
    html = _post(f"{CLIP}/openULS0201017Q.do", {
        "cntyCd": "KR", "aplyYy": year, "cntyNm": "한국", "compareCrrspndNation": "KR", "sctYear": f"{year}0101",
        "hstdYear": f"{year}0101", "hsCompareYN": "NO", "tabTpcd": "3", "manlOrgnTpcd": "01", "sctCd": "04",
        "hstdCd": heading[:2], "hsfdCd": heading, "searchVal": heading})
    return parse_main_rates(html)


def parse_main_rates(html: str) -> dict:
    """국내주요세율 화면 HTML에서 기간이 붙은 세율(한-EU)을 품목번호별로 뽑는다."""
    out = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        # 세율 칸은 「0% -&lt;br /&gt;(2026-07-01 ~ …)」처럼 이스케이프되어 있어 풀고 나서 태그를 지운다
        cells = [re.sub(r"<[^>]+>", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", c))) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        cells = [re.sub(r"\s+", " ", c).strip() for c in cells]
        if len(cells) > 4 and re.fullmatch(r"\d{4}", cells[0]) and re.fullmatch(r"\d{2}", cells[1]) and re.fullmatch(r"\d{4}", cells[2]):
            spans = re.findall(r"([\d.]+)%\s*-\s*\(\s*(\d{4}-\d{2}-\d{2})\s*~\s*(\d{4}-\d{2}-\d{2})\s*\)", " ".join(cells))
            if spans:
                out[cells[0] + cells[1] + cells[2]] = [(float(r), s.replace("-", ""), e.replace("-", "")) for r, s, e in spans]
    return out


def fta_yearly(nation: str, fta_id: str, hs: str) -> dict:
    """FTA 포털 연도별 협정세율: {연도: 세율 문자열}"""
    out = {}
    for cl in ("1", "01"):
        html = _get(f"{FTA}?nationId={nation}&ftaId={fta_id}&hsNo={hs}&clTy={cl}")
        for y, v in re.findall(r"<t[dh][^>]*>\s*(\d{4})\s*</t[dh]>\s*<t[dh][^>]*>\s*([^<]*?)\s*</t[dh]>", html):
            out[y] = v
        if out:
            break
    return out


def valid_on(rows, code, on):
    return [x for x in rows if x["code"] == code and x["start"] <= on <= x["end"]]


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    on = argv[0] if argv else date.today().strftime("%Y%m%d")
    year = on[:4]
    rules = list(csv.DictReader(open(ROOT / "config" / "fta_rules.csv", encoding="utf-8-sig")))
    hs_list = sorted({r["hs_code"] for r in rules})
    snap = {"checked_on": on, "history": {}, "eu_next": {}, "uk_yearly": {}}
    for hs in hs_list:
        snap["history"][hs] = tariff_history(hs)
    for heading in sorted({hs[:4] for hs in hs_list}):
        snap["eu_next"].update(main_rates_eu_next(heading, year))
    for hs in hs_list:
        snap["uk_yearly"][hs] = fta_yearly("GB", "KORGB", hs)

    results = []  # (행 설명, 항목, 규칙표 값, 공식 값, 일치 여부, 근거)
    for r in rules:
        hs, hist = r["hs_code"], snap["history"][r["hs_code"]]
        label = f"{r['origin']} {hs} {r['agreement']}"
        g = valid_on(hist, "F", on) or valid_on(hist, "A", on)
        gv = g[0]["rate"] if g else None
        mine = round(float(r["general_rate"]) * 100, 4)
        results.append((label, "일반세율", mine, gv, gv is not None and abs(gv - mine) < 1e-6, f"관세이력 {g[0]['code'] if g else '-'}"))
        if r["agreement"] == "없음":
            codes = {x["code"] for x in hist}
            ok = not any(c.startswith("F" + r["origin"]) for c in codes)
            results.append((label, "협정 없음", "없음", "해당 국가 협정세율 구분 없음" if ok else "협정세율 구분 있음", ok, "관세이력 세율 구분 목록"))
            continue
        code, mine_p = r["source_code"], round(float(r["preferential_rate"]) * 100, 4)
        s, e = r["period"].split("~")
        official = valid_on(hist, code, on)
        if official:
            o = official[0]
            ok = abs(o["rate"] - mine_p) < 1e-6 and (o["start"], o["end"]) == (s, e)
            results.append((label, "협정세율·기간", f"{mine_p:g}% {s}~{e}", f"{o['rate']:g}% {o['start']}~{o['end']}", ok, f"관세이력 {code}"))
        elif code == "FEU1":  # 국내주요세율의 기간별 값이 규칙표 기간을 같은 세율로 빈틈없이 덮는지 본다
            spans = sorted(x for x in snap["eu_next"].get(hs, []) if abs(x[0] - mine_p) < 1e-6)
            ok = bool(spans) and spans[0][1] <= s and spans[-1][2] >= e and all(
                (date.fromisoformat(f"{b[1][:4]}-{b[1][4:6]}-{b[1][6:]}") - date.fromisoformat(f"{a[2][:4]}-{a[2][4:6]}-{a[2][6:]}")).days == 1
                for a, b in zip(spans, spans[1:]))
            results.append((label, "협정세율·기간", f"{mine_p:g}% {s}~{e}",
                            " + ".join(f"{x[0]:g}% {x[1]}~{x[2]}" for x in snap["eu_next"].get(hs, [])) or "국내주요세율에서 찾지 못함", ok, "국내주요세율 FEU1"))
        elif code == "FGB1":  # 상반기는 관세이력, 다음 해부터는 FTA 포털 연도별 세율이 모두 0%이면 하반기도 0%(철폐 완료)
            yearly = snap["uk_yearly"].get(hs, {})
            h1 = [x for x in hist if x["code"] == "FGB1" and x["start"] == s]
            nxt = yearly.get(str(int(year) + 1))
            ok = (mine_p == 0 and nxt is not None and float(nxt or "nan") == 0 and bool(h1) and h1[0]["rate"] == 0
                  and e == f"{year}1231")
            results.append((label, "협정세율·기간", f"{mine_p:g}% {s}~{e}",
                            f"{h1[0]['rate']:g}% {h1[0]['start']}~{h1[0]['end']}(관세이력), {int(year) + 1}년 {nxt}%(FTA 포털)" if h1 else "확인 못함",
                            ok, "관세이력 FGB1 + FTA 포털 연도별"))
        else:
            results.append((label, "협정세율·기간", f"{mine_p:g}% {s}~{e}", "기준일에 유효한 공식 값 없음", False, f"관세이력 {code}"))

    # 주종별 일반세율(tax_rules.csv)은 대표 품목번호의 공식 일반세율과 견준다
    rep = {"whisky": "2208309000", "sake": "2206002010", "wine": "2204219000", "brandy": "2208201000", "rum": "2208400000",
           "gin": "2208500000", "vodka": "2208600000", "tequila": "2208907000", "beer": "2203000000", "takju": "2206002030"}
    for t in csv.DictReader(open(ROOT / "config" / "tax_rules.csv", encoding="utf-8-sig")):
        hist = snap["history"].get(rep.get(t["liquor_type"], ""), [])
        g = valid_on(hist, "F", on) or valid_on(hist, "A", on)
        mine = round(float(t["general_customs_rate"]) * 100, 4)
        results.append((f"{t['name_ko']} {rep.get(t['liquor_type'])}", "주종 일반세율(tax_rules)", mine, g[0]["rate"] if g else None,
                        bool(g) and abs(g[0]["rate"] - mine) < 1e-6, f"관세이력 {g[0]['code'] if g else '-'}"))

    names = {hs: (v[0]["name"] if v else "") for hs, v in snap["history"].items()}
    out_dir = ROOT / "docs" / "verification"
    (out_dir / f"official_snapshot_{on}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    bad = [x for x in results if not x[4]]
    rows_ok = len({x[0] for x in results if x[1] != "주종 일반세율(tax_rules)"} - {x[0] for x in bad})
    lines = [f"# 세율 규칙표 공식 대조 결과 ({on[:4]}-{on[4:6]}-{on[6:]})", "",
             "`python tools/verify_rules_official.py`가 만든 파일이다. 규칙표를 새로 만들 때마다 다시 실행한다.", "",
             "| 대조 대상 | 결과 |", "|---|---|",
             f"| FTA 규칙표 행(`config/fta_rules.csv`) | {len(rules):,}행 중 {rows_ok:,}행 모든 항목 일치 |",
             f"| 대조한 항목 수 | {len(results):,}개 중 {len(results) - len(bad):,}개 일치, 불일치 {len(bad)}개 |",
             "| 공식 자료 | 관세법령정보포털 관세이력 조회·국내주요세율, 관세청 FTA 포털 연도별 협정세율 |",
             f"| 받은 공식 값 | `official_snapshot_{on}.json` |", "",
             "## 품목번호별 공식 품목명", "", "| 품목번호 | 공식 품목명 |", "|---|---|"]
    lines += [f"| {hs} | {names[hs]} |" for hs in hs_list]
    lines += ["", "## 불일치", ""]
    lines += (["| 행 | 항목 | 규칙표 | 공식 | 근거 |", "|---|---|---|---|---|"] + [f"| {a} | {b} | {c} | {d} | {f} |" for a, b, c, d, _, f in bad]
              if bad else ["없음."])
    lines += ["", "## 표본(원산지별 첫 행과 최종 아웃풋 품목)", "", "| 행 | 항목 | 규칙표 | 공식 | 일치 | 근거 |", "|---|---|---|---|---|---|"]
    keep = [x for x in results if x[0].split()[0] in ("JP", "US", "FR", "GB", "CN", "CL", "MX", "DE") and x[0].split()[1] in (
        "2208309000", "2203000000", "2204211000", "2208907000", "2208301000")]
    lines += [f"| {a} | {b} | {c} | {d} | {'O' if ok else 'X'} | {f} |" for a, b, c, d, ok, f in keep[:40]]
    (out_dir / "RULES_OFFICIAL_CHECK.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"규칙표 {len(rules)}행 중 {rows_ok}행 일치, 항목 {len(results)}개 중 불일치 {len(bad)}개 → docs/verification/RULES_OFFICIAL_CHECK.md")
    for x in bad[:10]:
        print("  불일치:", x[0], x[1], "규칙표", x[2], "공식", x[3])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
