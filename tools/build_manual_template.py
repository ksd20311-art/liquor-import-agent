"""기존 방법(사람이 사이트를 직접 조회하고 엑셀로 계산) 측정용 계산 양식을 만든다.

  python tools/build_manual_template.py            → docs/verification/기존방법_계산양식.xlsx (빈 양식)
  python tools/build_manual_template.py --filled   → 같은 폴더 기존방법_계산양식_검산.xlsx (야마자키 값을 넣은 검산본)

실무자는 계산 양식을 이미 갖고 있다고 보고, 측정은 「자료를 찾아 이 양식에 채워 넣는 시간」만 잰다.
양식의 계산식은 법 조문 순서(관세 → 주세 → 교육세 → 부가세)를 엑셀 수식으로 적은 것이며 에이전트 코드와 독립이다.
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
F = "Arial"
BLUE = Font(name=F, color="0000FF")
BOLD = Font(name=F, bold=True)
NORM = Font(name=F)
GREY = Font(name=F, color="808080", italic=True)
TITLE = Font(name=F, bold=True, size=13)
YELLOW = PatternFill("solid", fgColor="FFFF00")
HEAD = PatternFill("solid", fgColor="DDE6F0")
THIN = Border(bottom=Side(style="thin", color="BBBBBB"))
WON = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'


def inp(ws, cell, value=None, fmt=None):
    c = ws[cell]
    c.value = value
    c.font, c.fill = BLUE, YELLOW
    if fmt:
        c.number_format = fmt
    return c


def build(filled: bool):
    wb = Workbook()

    # ---- 사용법 ------------------------------------------------------------
    u = wb.active
    u.title = "사용법"
    lines = [
        ("기존 방법 계산 양식 (사람이 사이트를 조회해 채우는 양식)", TITLE),
        ("노란 칸(파란 글자)만 채운다. 나머지는 수식이라 자동으로 계산된다.", NORM),
        ("순서: ① 원가계산 시트 → ② 시장 시트 → ③ 경쟁제품 시트 → ④ 요약 시트에서 결과 확인", NORM),
        ("", NORM),
        ("어디서 찾나", BOLD),
        ("과세환율: 관세청 수출입무역통계(tradedata.go.kr) 「관세환율정보」 또는 UNI-PASS, 이번 주 수입 과세환율", NORM),
        ("관세율: 관세법령정보포털(unipass.customs.go.kr/clip) 국내주요세율 또는 FTA 포털(customs.go.kr/ftaportalkor) 「FTA 수입세율 조회」", NORM),
        ("주세율·리터당 세액: 국가법령정보센터(law.go.kr) 주세법 제8조 / 교육세율: 교육세법 제5조(주세율 70% 초과·맥주는 30%, 그 밖은 10%)", NORM),
        ("무역통계: tradedata.go.kr → 수출입통계 → 수출입 실적 → 품목별+국가별, 수입, 월별 24개월, kg", NORM),
        ("국내 경쟁제품: 데일리샷 등 한 판매채널에서 용량·유형·숙성연수가 비슷한 제품 3~5개", NORM),
        ("", NORM),
        ("계산식(법 조문 순서)", BOLD),
        ("과세가격 = (현지가 + 운임·보험료) × 과세환율", NORM),
        ("관세 = 과세가격 × 관세율 / 주세 = (과세가격 + 관세) × 주세율, 종량세는 용량(L) × 리터당 세액", NORM),
        ("교육세 = 주세 × 교육세율 / 부가세 = (과세가격 + 관세 + 주세 + 교육세) × 10% / 도착 원가 = 위 합계 + 통관·국내운송비", NORM),
        ("매입가 상한 = 도착 원가가 「국내 기준가 ÷ (1 + 목표 이익률)」과 같아지는 현지가(위 식을 거꾸로 푼 값)", NORM),
        ("", NORM),
        ("측정할 때: 이 양식을 만드는 시간은 재지 않는다(실무자는 양식을 이미 갖고 있다고 본다). 자료를 찾아 채우는 시간만 단계별로 잰다.", GREY),
    ]
    for i, (t, f) in enumerate(lines, 1):
        u.cell(row=i, column=1, value=t).font = f
    u.column_dimensions["A"].width = 120

    # ---- 원가계산 ------------------------------------------------------------
    c = wb.create_sheet("원가계산")
    c["A1"], c["A1"].font = "원가 계산 (후보 1건)", TITLE
    c["A2"], c["A2"].font = "노란 칸에 입력. 예시는 C열(회색)", GREY
    rows = [
        ("후보 제품명", "B4", None, "산토리 야마자키 12년 700ml"),
        ("현지 가격(현지 통화, 1병)", "B5", "#,##0.00", "23000"),
        ("과세환율(원/통화 1단위, 100엔당이면 ÷100)", "B6", "0.0000", "8.3599"),
        ("과세 방식(종가 / 종량)", "B7", None, "종가(맥주·탁주는 종량)"),
        ("협정세율", "B8", PCT, "0.133 → 13.3%"),
        ("일반세율", "B9", PCT, "0.2 → 20%"),
        ("주세율(종가세)", "B10", PCT, "0.72 → 72%"),
        ("리터당 세액(종량세, 원)", "B11", "#,##0.0", "885.7(맥주)"),
        ("용량(ml)", "B12", "#,##0", "700"),
        ("교육세율(주세 대비)", "B13", PCT, "0.3 → 30%"),
        ("운임·보험료(현지 통화, 1병)", "B14", "#,##0.00", "0(견적 전)"),
        ("통관·국내운송비(원, 1병)", "B15", WON, "0(견적 전)"),
        ("목표 이익률", "B16", PCT, "0.3 → 30%"),
    ]
    for label, cell, fmt, ex in rows:
        r = int(cell[1:])
        c.cell(row=r, column=1, value=label).font = NORM
        inp(c, cell, None, fmt)
        c.cell(row=r, column=3, value=f"예: {ex}").font = GREY
    dv = DataValidation(type="list", formula1='"종가,종량"', allow_blank=True)
    c.add_data_validation(dv)
    dv.add("B7")
    if filled:
        for cell, v in {"B4": "산토리 야마자키 12년 700ml", "B5": 23000, "B6": 8.3599, "B7": "종가", "B8": 0.133, "B9": 0.2,
                        "B10": 0.72, "B11": 0, "B12": 700, "B13": 0.3, "B14": 0, "B15": 0, "B16": 0.3}.items():
            c[cell] = v
    c["A18"], c["B18"], c["C18"] = "항목(원)", "협정세율", "일반세율"
    for x in ("A18", "B18", "C18"):
        c[x].font, c[x].fill = BOLD, HEAD
    calc = [("적용 관세율", "=$B$8", "=$B$9", PCT),
            ("과세가격", "=($B$5+$B$14)*$B$6", "=($B$5+$B$14)*$B$6", WON),
            ("관세", "=B20*B19", "=C20*C19", WON),
            ("주세", '=IF($B$7="종량",$B$12/1000*$B$11,(B20+B21)*$B$10)', '=IF($B$7="종량",$B$12/1000*$B$11,(C20+C21)*$B$10)', WON),
            ("교육세", "=B22*$B$13", "=C22*$B$13", WON),
            ("부가세", "=(B20+B21+B22+B23)*0.1", "=(C20+C21+C22+C23)*0.1", WON),
            ("통관·국내운송비", "=$B$15", "=$B$15", WON),
            ("도착 원가", "=B20+B21+B22+B23+B24+B25", "=C20+C21+C22+C23+C24+C25", WON)]
    for i, (lab, f1, f2, fmt) in enumerate(calc, 19):
        c.cell(row=i, column=1, value=lab).font = BOLD if lab == "도착 원가" else NORM
        for col, f in ((2, f1), (3, f2)):
            x = c.cell(row=i, column=col, value=f)
            x.number_format, x.font = fmt, BOLD if lab == "도착 원가" else NORM
    c["A28"], c["A28"].font = "부가세율 10%는 부가가치세법 고정값. 운임·통관비를 0으로 두면 견적 전 참고 원가다.", GREY
    for col, wdt in (("A", 40), ("B", 18), ("C", 30)):
        c.column_dimensions[col].width = wdt

    # ---- 시장 ------------------------------------------------------------------
    m = wb.create_sheet("시장")
    m["A1"], m["A1"].font = "무역통계 24개월 (품목번호·원산지 수입, 오래된 달부터)", TITLE
    m["A2"], m["A2"].font = "B·C열에 월별 수입금액(달러)과 수입중량(kg)을 옮긴다. 1행 = 24개월 전, 24행 = 최근월", GREY
    for col, h in zip("ABC", ("월(예: 2024.11)", "수입금액(달러)", "수입중량(kg)")):
        m[f"{col}3"], m[f"{col}3"].font, m[f"{col}3"].fill = h, BOLD, HEAD
    for r in range(4, 28):
        inp(m, f"A{r}")
        inp(m, f"B{r}", None, "#,##0")
        inp(m, f"C{r}", None, "#,##0")
    m["E3"], m["F3"], m["G3"], m["H3"] = "기간", "수입액 증감", "물량 증감", "평균 단가 증감"
    for x in ("E3", "F3", "G3", "H3"):
        m[x].font, m[x].fill = BOLD, HEAD
    # 최근 12개월 = 16~27행, 전년 = 4~15행 / 최근 3개월 = 25~27행, 전년 = 13~15행
    per = [("최근 12개월 vs 전년", "B16:B27", "B4:B15", "C16:C27", "C4:C15"),
           ("최근 3개월 vs 전년", "B25:B27", "B13:B15", "C25:C27", "C13:C15")]
    for i, (lab, u1, u0, k1, k0) in enumerate(per, 4):
        m[f"E{i}"] = lab
        m[f"F{i}"] = f"=IFERROR(SUM({u1})/SUM({u0})-1,\"\")"
        m[f"G{i}"] = f"=IFERROR(SUM({k1})/SUM({k0})-1,\"\")"
        m[f"H{i}"] = f"=IFERROR((SUM({u1})/SUM({k1}))/(SUM({u0})/SUM({k0}))-1,\"\")"
        for col in "FGH":
            m[f"{col}{i}"].number_format = PCT
    m["E7"], m["E7"].font = "해석(2문장): 무엇이 수입액 변화를 이끌었나 / 이 자료로 말할 수 없는 것", BOLD
    inp(m, "E8")
    m["E8"].alignment = Alignment(wrap_text=True, vertical="top")
    m.merge_cells("E8:H12")
    for col, wdt in (("A", 14), ("B", 16), ("C", 14), ("D", 3), ("E", 22), ("F", 14), ("G", 14), ("H", 16)):
        m.column_dimensions[col].width = wdt

    # ---- 경쟁제품 ---------------------------------------------------------------
    k = wb.create_sheet("경쟁제품")
    k["A1"], k["A1"].font = "국내 경쟁제품과 매입가 상한", TITLE
    k["A2"], k["A2"].font = "같은 판매채널에서 비교 가능한 제품 3~5개. 비교 조건이 다르면 「제외」에 O를 적는다(기준가에서 빠짐)", GREY
    heads = ["제품명", "용량(ml)", "유형", "숙성연수", "판매채널·판매처", "판매가(원)", "확인일", "URL", "제외(O)", "후보 용량 환산가(원)"]
    for i, h in enumerate(heads, 1):
        x = k.cell(row=4, column=i, value=h)
        x.font, x.fill = BOLD, HEAD
    ex = ["예) 하쿠슈 12년", 700, "재패니즈 싱글몰트", 12, "데일리샷 스토어", 390000, "2026-11-28", "https://...", "", "(예시 줄은 계산에 안 들어감)"]
    for i, v in enumerate(ex, 1):
        k.cell(row=3, column=i, value=v).font = GREY
    for r in range(5, 10):
        for col in "ABCDEFGHI":
            inp(k, f"{col}{r}", None, WON if col == "F" else ("#,##0" if col == "B" else None))
        k[f"J{r}"] = f'=IF(OR(F{r}="",B{r}="",B{r}=0,I{r}="O"),"",F{r}*원가계산!$B$12/B{r})'
        k[f"J{r}"].number_format = WON
    out = [("국내 기준가(환산가 중앙값, 원)", "=IFERROR(MEDIAN(J5:J9),\"\")", WON),
           ("기준가에 쓴 제품 수", "=COUNT(J5:J9)", "0"),
           ("도착 원가 상한(원) = 기준가 ÷ (1 + 목표 이익률)", "=IFERROR(B12/(1+원가계산!$B$16),\"\")", WON),
           ("매입가 상한(현지 통화, 협정세율)",
            '=IFERROR(IF(원가계산!$B$7="종량",((B14-원가계산!$B$15)/1.1-원가계산!$B$12/1000*원가계산!$B$11*(1+원가계산!$B$13))/(1+원가계산!$B$8),'
            '(B14-원가계산!$B$15)/1.1/((1+원가계산!$B$8)*(1+원가계산!$B$10*(1+원가계산!$B$13))))/원가계산!$B$6-원가계산!$B$14,"")', "#,##0.00"),
           ("매입가 상한(현지 통화, 일반세율)",
            '=IFERROR(IF(원가계산!$B$7="종량",((B14-원가계산!$B$15)/1.1-원가계산!$B$12/1000*원가계산!$B$11*(1+원가계산!$B$13))/(1+원가계산!$B$9),'
            '(B14-원가계산!$B$15)/1.1/((1+원가계산!$B$9)*(1+원가계산!$B$10*(1+원가계산!$B$13))))/원가계산!$B$6-원가계산!$B$14,"")', "#,##0.00"),
           ("지금 가격 대비(협정세율 상한 ÷ 현지 가격 - 1)", "=IFERROR(B15/원가계산!$B$5-1,\"\")", PCT),
           ("지금 가격으로 남는 이익률(협정세율)", "=IFERROR(B12/원가계산!$B$26-1,\"\")", PCT)]
    for i, (lab, f, fmt) in enumerate(out, 12):
        k.cell(row=i, column=1, value=lab).font = BOLD
        x = k.cell(row=i, column=2, value=f)
        x.number_format = fmt
    k["A20"], k["A20"].font = "매입가 상한은 도착 원가 식을 거꾸로 푼 값(가정: 운임·통관비는 원가계산 시트 값, 판매가 = 도착 원가 × (1 + 이익률)).", GREY
    if filled:
        demo = [("야마자키 12년(후보와 같은 제품)", 700, "재패니즈 싱글몰트", 12, "데일리샷 스토어", 390000),
                ("하쿠슈 12년", 700, "재패니즈 싱글몰트", 12, "데일리샷 스토어", 390000),
                ("요이치 10년", 700, "재패니즈 싱글몰트", 10, "데일리샷 스토어", 420000),
                ("맥캘란 12년 더블 캐스크", 700, "스카치 싱글몰트", 12, "데일리샷 스토어", 109000)]
        for r, row in enumerate(demo, 5):
            for col, v in zip("ABCDEF", row):
                k[f"{col}{r}"] = v
        k["I8"] = "O"
    for col, wdt in zip("ABCDEFGHIJ", (44, 10, 18, 9, 18, 14, 12, 24, 8, 20)):
        k.column_dimensions[col].width = wdt

    # ---- 요약 ------------------------------------------------------------------
    s = wb.create_sheet("요약")
    s["A1"], s["A1"].font = "결과 요약 (측정이 끝나면 이 값을 기록표에 옮긴다)", TITLE
    summ = [("후보", "=원가계산!B4", None),
            ("도착 원가(협정세율, 원)", "=원가계산!B26", WON), ("도착 원가(일반세율, 원)", "=원가계산!C26", WON),
            ("최근 12개월 수입액·물량·평균 단가 증감", '=IFERROR(TEXT(시장!F4,"+0.0%;-0.0%")&" / "&TEXT(시장!G4,"+0.0%;-0.0%")&" / "&TEXT(시장!H4,"+0.0%;-0.0%"),"")', None),
            ("최근 3개월 수입액·물량·평균 단가 증감", '=IFERROR(TEXT(시장!F5,"+0.0%;-0.0%")&" / "&TEXT(시장!G5,"+0.0%;-0.0%")&" / "&TEXT(시장!H5,"+0.0%;-0.0%"),"")', None),
            ("국내 기준가(원)", "=경쟁제품!B12", WON),
            ("매입가 상한(협정세율, 현지 통화)", "=경쟁제품!B15", "#,##0.00"),
            ("지금 가격 대비", "=경쟁제품!B17", PCT)]
    for i, (lab, f, fmt) in enumerate(summ, 3):
        s.cell(row=i, column=1, value=lab).font = BOLD
        x = s.cell(row=i, column=2, value=f)
        x.font = Font(name=F, color="008000")
        if fmt:
            x.number_format = fmt
    s["A12"], s["A12"].font = "결론 1문장(지금 가격으로 검토할 만한가):", BOLD
    inp(s, "B12")
    s.column_dimensions["A"].width = 44
    s.column_dimensions["B"].width = 44
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.font and cell.font.name != F:
                    cell.font = Font(name=F, bold=cell.font.bold, italic=cell.font.italic, color=cell.font.color, size=cell.font.size)
    name = "기존방법_계산양식_검산.xlsx" if filled else "기존방법_계산양식.xlsx"
    path = ROOT / "docs" / "verification" / name
    wb.save(path)
    print(path)


if __name__ == "__main__":
    build("--filled" in sys.argv)
