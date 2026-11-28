"""후보 검토 보조(2026-11 중간 평가 보완):
1) 제품 정보(주종·품목 코드·용량·도수·원산지·생산지·원산지증명서)를 값·근거·상태로 정리하고, 부족한 자료를 구체적으로 요청한다.
2) 비교 가능한 국내 경쟁제품 가격(사람이 조사한 CSV)을 읽어 후보 용량 기준으로 견준다.
3) 경쟁제품 가격·목표 이익·원가 가정을 연결해 「현지 매입가가 얼마 이하면 검토할 만한지」를 역산한다(가정 시뮬레이션).
"""
import csv
import statistics
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 상태: 확인(문서 근거) / 입력값(근거 자료 미기재) / 추정(자동) / 미확인
CONFIRMED, GIVEN, GUESSED, MISSING = "확인", "입력값", "추정", "미확인"

REQUESTS = {
    "liquor_type": "라벨이나 판매 페이지의 주종 표기(예: Single Malt Whisky, Beer)",
    "hs_code": "주종·제조 방식에 맞는 품목 코드(HS 10자리)를 관세사나 관세청 품목분류로 확인",
    "volume_ml": "라벨이나 판매 페이지의 용량(ml) 표기",
    "abv_percent": "라벨이나 판매 페이지의 알코올 도수(% vol) 표기",
    "origin_country": "라벨의 원산지 표기(Product of / Made in / 原産国) 사진이나 판매 페이지 URL. 원산지를 모르면 구매국으로 대신하지 않으며 FTA 판정과 수입 추이 분석을 하지 않는다",
    "made_in_origin": "생산지(증류소·양조장) 정보. 제조사 공식 페이지나 수출자의 확인",
    "has_certificate": "거래처(수출자)에 FTA 원산지증명서 발급 가능 여부와 방식(기관 발급·자율 발급)을 문의",
}


def _status(src: str) -> str:
    if not src:
        return MISSING
    if src.startswith("자동 추정"):
        return GUESSED
    if "미기재" in src or src.startswith("제품명 표기") or src.startswith("입력 파일"):
        return GIVEN
    return CONFIRMED


def product_evidence(inp: dict, type_name: str, country_names: dict) -> dict:
    """반환: {"rows": [[항목, 값, 근거, 상태]], "requests": [문장]}. 사람이 확인해야 할 값은 추정하지 않고 「미확인」으로 둔다."""
    src = dict(inp.get("sources") or {})
    if inp.get("abv_source") and not src.get("abv_percent"):
        src["abv_percent"] = inp["abv_source"]
    legacy = "입력 파일(근거 자료 미기재)"  # 근거를 적지 않은 예전 입력 파일
    rows, req = [], []

    def add(key, label, value, source):
        st = _status(source) if value not in (None, "", "모름") else MISSING
        rows.append([label, value if value not in (None, "") else "-", source or "-", st])
        if st != CONFIRMED and key in REQUESTS:
            req.append(f"{label}: {REQUESTS[key]}")

    add("liquor_type", "주종", type_name, src.get("liquor_type") or legacy)
    add("hs_code", "품목 코드(HS)", inp.get("hs_code"),
        src.get("hs_code") or ("사용자 지정(근거 자료 미기재)" if inp.get("info_confirmed") else "자동 추정(주종·제품명 규칙)"))
    vol = inp.get("volume_ml")
    add("volume_ml", "용량", f"{int(vol):,}ml" if vol else None, src.get("volume_ml") or (legacy if vol else None))
    abv = inp.get("abv_percent")
    add("abv_percent", "도수", f"{float(abv):g}%" if abv else None, src.get("abv_percent") or (legacy if abv else None))
    org = inp.get("origin_country")
    add("origin_country", "원산지", country_names.get(org, org) if org else None, src.get("origin_country") or (legacy if org else None))
    for key, label in (("made_in_origin", "원산지 국가에서 생산"), ("has_certificate", "원산지증명서 발급 가능")):
        ans = inp.get(key) or "모름"
        if ans == "모름":
            rows.append([label, "모름", "확인 전(추정하지 않음)", MISSING])
            req.append(f"{label}: {REQUESTS[key]}")
        else:
            s = src.get(key) or "사용자 응답(서류 확인 전)"
            rows.append([label, ans, s, _status(s) if src.get(key) else GIVEN])
            if not src.get(key):
                req.append(f"{label}: 응답 「{ans}」를 뒷받침할 서류("+ ("수출자 확인서" if key == "made_in_origin" else "원산지증명서 사본") + ")")
    return {"rows": rows, "requests": req}


# ---- 국내 경쟁제품 ------------------------------------------------------------
STALE_DAYS = 30  # 경쟁제품 가격 확인일이 이보다 오래되면 다시 확인하라고 알린다(자동 수집하지 않음)
COLS = ["제품명", "용량ml", "유형", "숙성연수", "도수", "판매채널", "판매처", "가격원", "확인일", "URL", "비고"]


def load_competitors(path) -> list:
    """사람이 조사한 경쟁제품 CSV(inputs/competitors_*.csv). 가격·용량이 없는 줄은 뺀다."""
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        return []
    out = []
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                price = float(str(r.get("가격원", "")).replace(",", "").replace("원", "").strip())
                vol = float(str(r.get("용량ml", "")).replace(",", "").replace("ml", "").strip())
            except ValueError:
                continue
            if price > 0 and vol > 0 and (r.get("제품명") or "").strip():
                out.append({"name": r["제품명"].strip(), "volume_ml": vol, "type": (r.get("유형") or "").strip(),
                            "aged": (r.get("숙성연수") or "").strip(), "abv": (r.get("도수") or "").strip(),
                            "channel": (r.get("판매채널") or "").strip(), "shop": (r.get("판매처") or "").strip(),
                            "price": price, "checked": (r.get("확인일") or "").strip(), "url": (r.get("URL") or "").strip(),
                            "note": (r.get("비고") or "").strip()})
    return out


def compare_competitors(rows: list, inp: dict) -> dict:
    """후보 용량 기준 환산가와 비교 조건 차이를 정리하고 기준가(중앙값)를 정한다."""
    if not rows:
        return None
    vol = float(inp.get("volume_ml") or 0)
    channels = [r["channel"] for r in rows if r["channel"]]
    main_ch = max(set(channels), key=channels.count) if channels else ""
    for r in rows:
        r["per_cand"] = r["price"] * vol / r["volume_ml"] if vol else r["price"]
        flags = []
        if vol and abs(r["volume_ml"] / vol - 1) > 0.1:
            flags.append("용량 다름(환산)")
        if inp.get("product_type") and r["type"] and r["type"] != inp["product_type"]:
            flags.append("유형 다름")
        if inp.get("aged_years") and r["aged"]:
            try:  # 숙성연수는 2년 차이까지 같은 등급으로 본다(10년·12년 등), 그보다 크면 비교 조건 다름
                if abs(float(r["aged"].rstrip("년")) - float(str(inp["aged_years"]).rstrip("년"))) > 2:
                    flags.append("숙성연수 다름")
            except ValueError:
                flags.append("숙성연수 다름")
        if main_ch and r["channel"] and r["channel"] != main_ch:
            flags.append("판매채널 다름")
        r["flags"] = flags
    comparable = [r for r in rows if not r["flags"]] or rows
    prices = [r["per_cand"] for r in comparable]
    return {"rows": rows, "n": len(rows), "n_used": len(comparable), "channel": main_ch,
            "ref": statistics.median(prices), "min": min(prices), "max": max(prices),
            "enough": len(comparable) >= 3,
            "checked": max((r["checked"] for r in rows if r["checked"]), default="")}


# ---- 검토할 만한 매입 조건(역산) ------------------------------------------------------
def purchase_conditions(ref_price: float, cost_fn, rates: dict, price_now: float, margins=(0.2, 0.3, 0.4)) -> dict:
    """도착 원가는 현지가에 대해 일차식(종가세는 비례, 종량세는 고정분 포함)이므로 두 점으로 기울기를 구해 거꾸로 푼다.
    목표 판매가 = 경쟁제품 기준가, 도착 원가 상한 = 기준가 ÷ (1 + 목표 이익률). cost_fn(price, rate) -> 도착 원가(원)."""
    out = {}
    for name, rate in rates.items():
        p1, p2 = float(price_now), float(price_now) * 2 or 1.0
        l1, l2 = float(cost_fn(p1, rate)), float(cost_fn(p2, rate))
        a = (l2 - l1) / (p2 - p1)
        b = l1 - a * p1
        rows = []
        for m in margins:
            cap = ref_price / (1 + m)
            pmax = (cap - b) / a if a > 0 else None
            rows.append({"margin": m, "landed_cap": cap, "price_max": pmax if pmax and pmax > 0 else None,
                         "vs_now_pct": ((pmax / p1 - 1) * 100) if pmax and pmax > 0 and p1 else None})
        out[name] = {"rows": rows, "landed_now": l1, "margin_now": ref_price / l1 - 1, "per_local": a}
    return out


def to_decimal(x) -> Decimal:
    return Decimal(str(x))
