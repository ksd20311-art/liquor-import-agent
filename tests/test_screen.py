"""후보 선별표: 같은 조건으로 계산한 후보들의 권고와 순서(중간 평가 「어떤 후보를 어떤 조건에서 검토할지」 보완)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import main as agent  # noqa: E402
import screen  # noqa: E402


def whisky(**kw):
    d = json.loads((ROOT / "inputs" / "candidate_whisky.json").read_text(encoding="utf-8"))
    d.update(local_price=22500, checked_at="2026-10-27")
    d.pop("competitors_file", None)
    d.update(kw)
    return d


def comps(price):
    return [{"name": n, "volume_ml": 700, "type": "", "aged": "", "abv": "", "channel": "온라인몰", "shop": "가게",
             "price": price, "checked": "2026-10-27", "url": "", "note": ""} for n in ("A", "B", "C")]


def test_grades_and_order():
    rows = [screen.summarize(agent.build_result(whisky(product_name_ko="비싼 후보", competitors=comps(300000)), sample=True)),
            screen.summarize(agent.build_result(whisky(product_name_ko="싼 후보", local_price=10000, competitors=comps(390000)), sample=True)),
            screen.summarize(agent.build_result(whisky(product_name_ko="가격 없는 후보"), sample=True)),
            screen.summarize(agent.build_result(whisky(product_name_ko="거의 되는 후보", local_price=16000, competitors=comps(390000)), sample=True))]
    g = {x["name"]: x["grade"] for x in rows}
    assert g["싼 후보"] == "견적 요청 우선" and g["비싼 후보"] == "후순위" and g["가격 없는 후보"] == "보류"
    assert g["거의 되는 후보"] == "조건부 검토"
    order = [x["name"] for x in screen.rank(rows)]
    assert order[0] == "싼 후보" and order[-1] == "가격 없는 후보"
    cheap = next(x for x in rows if x["name"] == "싼 후보")
    assert cheap["vs_now"] > 0 and any("견적 목표가" in s for s in cheap["next"]) and any("원산지증명서" in s for s in cheap["next"])
    doc = screen.build_html(rows)
    assert "가정 시뮬레이션" in doc and "후보 4건 중 1건 견적 요청 우선" in doc and doc.count("<tr") >= 5


def test_cli_makes_pdf_csv(tmp_path):
    code = screen.main([str(ROOT / "inputs" / "candidate_whisky.json"), str(ROOT / "inputs" / "candidate_beer.json"), "--sample", "--out", str(tmp_path)])
    assert code == 0
    csv_text = next(tmp_path.glob("screening_*.csv")).read_text(encoding="utf-8-sig")
    assert "견적 요청 우선" in csv_text and "후순위" in csv_text  # 아사히는 지금 가격으로 검토 가능, 야마자키는 후순위
    assert next(tmp_path.glob("screening_*.html")).exists()
