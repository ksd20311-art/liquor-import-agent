"""관세청 품목별 국가별 수출입실적(GW): 최근 12개월 수입액·중량·단가와 전년 동월 대비."""
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "data" / "samples"
TRADE_URL = "https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList"


def add_months(ym: str, n: int) -> str:
    y, m = int(ym[:4]), int(ym[4:6])
    t = y * 12 + (m - 1) + n
    return f"{t // 12:04d}{t % 12 + 1:02d}"


def parse_trade_xml(text: str) -> list:
    """월별 행만 반환(합계 행은 hsCd가 '-'라 제외). 오류 응답이면 빈 리스트."""
    root = ET.fromstring(text)
    if root.findtext(".//resultCode") not in (None, "00"):
        return []
    rows = []
    for it in root.iter("item"):
        ym = it.findtext("year") or ""
        if it.findtext("hsCd") in (None, "-") or not re.fullmatch(r"\d{4}\.\d{2}", ym):
            continue
        rows.append({"ym": ym.replace(".", ""), "usd": int(it.findtext("impDlr") or 0), "kg": int(it.findtext("impWgt") or 0)})
    return rows


def fetch_live(hs: str, country: str, end_ym: str, key: str, save: bool = False) -> list:
    """end_ym 포함 최근 24개월. 조회기간 1년 제한 때문에 2번 호출.
    save=True면 받은 응답(키 제거)을 data/samples에 저장해 키 없는 환경(샘플 모드)에서도 쓸 수 있게 한다."""
    rows = []
    for start, end in ((add_months(end_ym, -23), add_months(end_ym, -12)), (add_months(end_ym, -11), end_ym)):
        q = urllib.parse.urlencode({"serviceKey": key, "strtYymm": start, "endYymm": end, "hsSgn": hs, "cntyCd": country})
        with urllib.request.urlopen(f"{TRADE_URL}?{q}", timeout=60) as r:
            body = r.read().decode("utf-8")
        got = parse_trade_xml(body)
        rows += got
        if save and got:
            SAMPLES.mkdir(parents=True, exist_ok=True)
            (SAMPLES / f"trade_{country}_{hs}_{start}_{end}.xml").write_text(body.replace(key, "***"), encoding="utf-8")
    return rows


def load_samples(hs: str, country: str) -> list:
    rows = []
    for f in sorted(SAMPLES.glob(f"trade_{country}_{hs}_*.xml")):
        rows += parse_trade_xml(f.read_text(encoding="utf-8"))
    return rows


def build_series(rows: list) -> dict:
    """월별 표(최근 12개월)와 전년 대비 요약. 자료가 없으면 None."""
    by_month = {r["ym"]: r for r in rows}
    if not by_month:
        return None
    last = max(by_month)
    months = [add_months(last, -i) for i in range(11, -1, -1)]
    table = []
    for ym in months:
        cur = by_month.get(ym)
        prev = by_month.get(add_months(ym, -12))
        usd = cur["usd"] if cur else None
        kg = cur["kg"] if cur else None
        table.append({
            "ym": ym,
            "usd": usd,
            "kg": kg,
            "unit_usd_per_kg": (usd / kg) if cur and kg else None,
            "yoy_pct": ((usd / prev["usd"] - 1) * 100) if cur and prev and prev["usd"] else None,
        })
    cur12 = [by_month[m] for m in months if m in by_month]
    prev12 = [by_month[m] for m in (add_months(x, -12) for x in months) if m in by_month]
    summary = {
        "last_month": last,
        "usd_12m": sum(r["usd"] for r in cur12),
        "kg_12m": sum(r["kg"] for r in cur12),
        "usd_prev_12m": sum(r["usd"] for r in prev12) if len(prev12) == 12 else None,
        "months_available": len(cur12),
    }
    s = summary
    s["unit_12m"] = (s["usd_12m"] / s["kg_12m"]) if s["kg_12m"] else None
    s["yoy_12m_pct"] = ((s["usd_12m"] / s["usd_prev_12m"] - 1) * 100) if s["usd_prev_12m"] else None
    # 수입액·물량·평균 단가를 함께, 최근 12개월과 최근 3개월을 각각 전년 같은 기간과 비교한다
    s["periods"] = {n: compare_period(by_month, last, n) for n in (12, 3)}
    return {"table": table, "summary": summary}


def compare_period(by_month: dict, last: str, n: int):
    """최근 n개월과 전년 같은 n개월의 수입액·물량·평균 단가. 어느 한 달이라도 없으면 None(부분 비교는 하지 않는다)."""
    cur = [add_months(last, -i) for i in range(n)]
    prev = [add_months(m, -12) for m in cur]
    if not all(m in by_month for m in cur + prev):
        return None
    usd1, usd0 = sum(by_month[m]["usd"] for m in cur), sum(by_month[m]["usd"] for m in prev)
    kg1, kg0 = sum(by_month[m]["kg"] for m in cur), sum(by_month[m]["kg"] for m in prev)
    if not (usd0 and kg0 and kg1):
        return None
    unit1, unit0 = usd1 / kg1, usd0 / kg0
    return {"months": n, "from": cur[-1], "to": cur[0], "prev_from": prev[-1], "prev_to": prev[0],
            "usd": usd1, "usd_prev": usd0, "kg": kg1, "kg_prev": kg0, "unit": unit1, "unit_prev": unit0,
            "usd_pct": (usd1 / usd0 - 1) * 100, "kg_pct": (kg1 / kg0 - 1) * 100, "unit_pct": (unit1 / unit0 - 1) * 100}


def _dir(p: float, up: str, down: str, flat: str = "거의 같았다") -> str:
    return flat if abs(p) < 1 else (up if p > 0 else down)


def _driver(u: float, k: float, p: float) -> str:
    """수입액 변화(u)를 물량(k)과 평균 단가(p) 가운데 무엇이 이끌었는지 한 문장으로."""
    if abs(u) < 1:
        return f"수입액은 거의 같았고, 물량({k:+.1f}%)과 평균 단가({p:+.1f}%)의 변화가 서로 상쇄됐다." if abs(k) >= 1 else "수입액과 물량 모두 거의 같았다."
    if u > 0:
        if k >= 1 and p <= -1:
            return "물량은 크게 늘었지만 평균 단가가 내려 수입액 증가는 그보다 작았다."
        if p > k:
            return ("수입액 증가는 주로 평균 단가 상승에서 나왔다" + ("(물량은 오히려 줄었다)" if k <= -1 else f"(물량 {k:+.1f}%)")
                    + ". 따라서 수입액 증가만으로 수요가 늘었다고 판단할 수 없다.")
        return "수입액 증가는 주로 물량 증가에서 나와, 수입되는 양 자체가 늘었다."
    if k >= 1:
        return "물량은 늘었지만 평균 단가가 내려 수입액이 줄었다. 수입액 감소만으로 수요가 줄었다고 볼 수 없다."
    if p >= 1:
        return "평균 단가는 올랐지만 물량이 줄어 수입액이 줄었다."
    return "물량과 평균 단가가 함께 내려 수입액이 줄었다."


def read_market(summary: dict) -> list:
    """수입액·물량·평균 단가 변화를 함께 읽은 해석 문장. 이 자료로 말할 수 없는 것도 분명히 적는다."""
    out = []
    p12, p3 = summary.get("periods", {}).get(12), summary.get("periods", {}).get(3)
    for p, label in ((p12, "최근 12개월"), (p3, "최근 3개월")):
        if not p:
            continue
        out.append(f"{label}({p['from'][:4]}.{p['from'][4:]}~{p['to'][:4]}.{p['to'][4:]})은 전년 같은 기간보다 수입액 {p['usd_pct']:+.1f}%, "
                   f"물량 {p['kg_pct']:+.1f}%, 평균 단가 {p['unit_pct']:+.1f}%였다.")
    if p12:
        out.append(_driver(p12["usd_pct"], p12["kg_pct"], p12["unit_pct"]))
    if p12 and p3 and abs(p3["usd_pct"]) >= 1 and (p12["usd_pct"] > 0) != (p3["usd_pct"] > 0):
        out.append(f"다만 최근 3개월 수입액은 12개월 흐름과 반대로 {_dir(p3['usd_pct'], '늘었다', '줄었다')}. "
                   "흐름이 바뀌는 중일 수 있으므로 다음 달 자료로 다시 확인해야 한다.")
    if p12 or p3:
        out.append("평균 단가 변화가 같은 제품의 가격 인상 때문인지, 고가·저가 제품의 구성 변화 때문인지는 품목 코드 단위 합계인 이 자료만으로 구분할 수 없다.")
    return out


def get_trend(hs: str, country: str, end_ym: str, sample: bool, key: str = None, save: bool = False):
    """반환: (series 또는 None, 메시지). 실패해도 예외 대신 「자료 없음」 안내."""
    if not sample and not key:
        return None, "API 키가 없어 시장 추이를 조회하지 못했습니다(api_keys.env 설정 또는 --sample 모드 사용)."
    try:
        if sample:  # 저장 응답이 여러 기간 쌓여 있어도 기준일에 해당하는 24개월만 쓴다(실시간 조회와 같은 범위)
            lo = add_months(end_ym, -23)
            rows = [r for r in load_samples(hs, country) if lo <= r["ym"] <= end_ym]
        else:
            rows = fetch_live(hs, country, end_ym, key or "", save)
    except Exception as e:  # 실시간 조회 실패: 저장된 자료로 몰래 대신하지 않고 원인을 알린다
        from fx import api_error_reason
        return None, (f"무역통계 API 조회에 실패했습니다({api_error_reason(e, key or '')}). 호출 한도 소진이나 인터넷 연결 문제일 수 있으니 "
                      "잠시 후 다시 시도해 주세요. 이 리포트에서는 시장 추이를 비워 둡니다.")
    series = build_series(rows)
    if not series:
        return None, "무역통계 자료 없음(0건). HS 코드부터 확인하세요."
    return series, ""
