"""매월 자동 확인(사용자별): 개인 목록 저장소를 내려받은 폴더의 users/*.json을 하나씩 다시 계산하고,
기준을 넘은 후보가 있는 사용자에게 알림 메일(요약 + 알림 리포트 PDF)을 보낸다.

  python tools/monthly_users.py <개인 목록 저장소 폴더> [--app-url URL] [--dry-run]

GitHub Actions 기록은 공개될 수 있으므로 이메일·제품명은 출력하지 않고 건수만 출력한다.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import mailer  # noqa: E402
import report_html  # noqa: E402
import watch  # noqa: E402
from userstore import MAX_ITEMS  # noqa: E402


def mail_body(doc: dict, results: list, day: str, app_url: str) -> tuple:
    alerts = [r for r in results if "record" in r and r["record"]["alert"]]
    subject = f"[수입 주류 원가 알림] {day}: 등록 후보 {len(results)}건 중 {len(alerts)}건 기준 초과"
    lines = [f"{doc.get('name') or '사용자'}님, 등록하신 후보의 도착 원가를 {day} 기준으로 다시 계산했습니다.",
             f"등록 시점보다 기준(±{doc.get('threshold_pct', 5):g}%) 넘게 움직인 후보가 {len(alerts)}건 있습니다.", ""]
    lines += watch.console_lines(results)
    lines += ["", "자세한 원인 분해는 첨부한 알림 리포트(PDF)에 있습니다.",
              "현지가는 자동으로 모으지 않습니다. 현지가가 바뀌었으면 웹앱 「월간 변동 알림」 탭에서 새 값을 넣어 주세요.",
              "결과는 참고 원가이며 운임·보험료·통관비는 포함하지 않습니다. 실제 세액은 통관 때 관세사를 통해 확정됩니다.", ""]
    if app_url:
        lines.append(f"웹앱: {app_url}")
    lines.append("메일을 그만 받으려면 웹앱 「월간 변동 알림」 탭에서 「매월 알림 메일 받기」를 끄세요.")
    return subject, "\n".join(lines)


def run(base: Path, app_url: str = "", dry_run: bool = False, today: date = None, sample: bool = False) -> dict:
    files = sorted((base / "users").glob("*.json")) if (base / "users").exists() else []
    stat = {"users": len(files), "checked": 0, "alerts": 0, "mailed": 0, "failed": 0, "mail_failed": 0}
    can_mail = mailer.configured() and not dry_run
    for f in files:
        tmp = Path(tempfile.mkdtemp(prefix="liquor_user_"))
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
            if not doc.get("items"):
                continue
            doc["items"] = doc["items"][:MAX_ITEMS]
            wl = tmp / "watchlist.json"
            watch.save(doc, wl)
            results = watch.check(sample=sample, as_of=today, path=wl)
            doc = json.loads(wl.read_text(encoding="utf-8"))  # 확인 기록이 붙은 목록
            stat["checked"] += 1
            day = next((r["record"]["checked_at"] for r in results if "record" in r), (today or date.today()).isoformat())
            alerts = [r for r in results if "record" in r and r["record"]["alert"]]
            if alerts:
                stat["alerts"] += 1
            if alerts and doc.get("notify") and doc.get("email"):
                html = tmp / f"alert_{day.replace('-', '')}.html"
                html.write_text(watch.build_alert_html(results, day), encoding="utf-8")
                pdf = tmp / f"alert_{day.replace('-', '')}.pdf"
                pdf_bytes = pdf.read_bytes() if report_html.html_to_pdf(html, pdf) else None
                subject, body = mail_body(doc, results, day, app_url)
                if can_mail:
                    try:
                        mailer.send(mailer.build_message(doc["email"], subject, body, os.environ["MAIL_USER"], pdf_bytes, pdf.name))
                        doc["last_mail"] = day
                        stat["mailed"] += 1
                    except Exception:
                        stat["mail_failed"] += 1
            f.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:  # 한 사용자가 실패해도 나머지는 계속한다(내용은 기록에 남기지 않음)
            stat["failed"] += 1
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return stat


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="개인 목록 저장소를 내려받은 폴더")
    ap.add_argument("--app-url", default="")
    ap.add_argument("--dry-run", action="store_true", help="메일을 보내지 않고 계산만")
    a = ap.parse_args(argv)
    s = run(Path(a.base), a.app_url, a.dry_run)
    print(f"사용자 {s['users']}명 중 {s['checked']}명 확인, 알림 대상 {s['alerts']}명, 메일 발송 {s['mailed']}건, "
          f"확인 실패 {s['failed']}명, 메일 실패 {s['mail_failed']}건" + (" (메일 설정 없음)" if not mailer.configured() else ""))
    return 1 if s["failed"] or s["mail_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
