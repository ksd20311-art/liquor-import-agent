"""개인 목록 보관소와 사용자별 월간 확인(메일)."""
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import mailer  # noqa: E402
import monthly_users  # noqa: E402
import userstore  # noqa: E402
import watch  # noqa: E402

CAND = {"product_name": "Asahi Super Dry 350ml", "liquor_type": "beer", "hs_code": "2203000000", "origin_country": "JP",
        "purchase_country": "JP", "currency": "JPY", "local_price": 220, "volume_ml": 350, "checked_at": "2026-11-16"}


def test_user_key_hides_email():
    k = userstore.user_key("Someone@Example.com ")
    assert k == userstore.user_key("someone@example.com") and "example" not in k and len(k) == 24


def test_dirstore_roundtrip_conflict_delete(tmp_path):
    s = userstore.DirStore(tmp_path)
    assert s.load("a@b.com") == (None, None)
    v1 = s.save("a@b.com", userstore.new_doc("a@b.com", "가"))
    doc, v = s.load("a@b.com")
    assert doc["email"] == "a@b.com" and doc["notify"] is True and v == v1
    s.save("a@b.com", doc, v)  # 같은 판으로 저장하면 된다
    with pytest.raises(userstore.Conflict):
        s.save("a@b.com", doc, v1 - 1)  # 그사이 바뀌었으면 막는다
    s.delete("a@b.com")
    assert s.load("a@b.com") == (None, None)


def test_from_env_choices(tmp_path):
    assert userstore.from_env({}) is None
    assert isinstance(userstore.from_env({"USER_STORE_DIR": str(tmp_path)}), userstore.DirStore)
    assert isinstance(userstore.from_env({"DATA_REPO": "o/r", "DATA_REPO_TOKEN": "t"}), userstore.GitHubStore)


def test_githubstore_requests(monkeypatch):
    """GitHub API 요청 모양: 없으면 None, 저장은 base64+sha, 409는 충돌, 401은 권한 안내(토큰은 메시지에 없음)."""
    import base64
    import io
    import urllib.error
    calls, files = [], {}

    class Resp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(req, timeout=0):
        body = json.loads(req.data.decode()) if req.data else None
        calls.append((req.get_method(), req.full_url, req.headers.get("Authorization"), body))
        path = req.full_url.split("/contents/")[1]
        if req.get_method() == "GET":
            if path not in files:
                raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)
            return Resp(json.dumps({"content": files[path][0], "sha": files[path][1]}).encode())
        if req.get_method() == "PUT":
            if path in files and body.get("sha") != files[path][1]:
                raise urllib.error.HTTPError(req.full_url, 409, "conflict", {}, None)
            files[path] = (body["content"], f"sha{len(calls)}")
            return Resp(json.dumps({"content": {"sha": files[path][1]}}).encode())
        raise urllib.error.HTTPError(req.full_url, 401, "bad", {}, None)

    monkeypatch.setattr(userstore.urllib.request, "urlopen", fake)
    s = userstore.GitHubStore("owner/data", "secret-token")
    assert s.load("a@b.com") == (None, None)
    v = s.save("a@b.com", userstore.new_doc("a@b.com"))
    doc, v2 = s.load("a@b.com")
    assert v == v2 and doc["email"] == "a@b.com"
    assert calls[0][1].endswith(f"/repos/owner/data/contents/users/{userstore.user_key('a@b.com')}.json")
    assert calls[1][2] == "Bearer secret-token" and "sha" not in calls[1][3]
    assert json.loads(base64.b64decode(calls[1][3]["content"]))["email"] == "a@b.com"
    with pytest.raises(userstore.Conflict):
        s.save("a@b.com", doc, "old-sha")
    with pytest.raises(userstore.StoreError) as ei:
        s._call("DELETE", "users/x.json", {"sha": "1"})
    assert "secret-token" not in str(ei.value)


def _user(base, email, price_now, notify=True):
    """7월 27일에 220엔으로 등록하고, 지금 현지가를 price_now로 바꾼 사용자 목록."""
    wl = base / "tmp_wl.json"
    watch.save(userstore.new_doc(email, "시험"), wl)
    watch.add(dict(CAND), sample=True, as_of=date(2026, 7, 27), path=wl)
    watch.update_price("w1", str(price_now), path=wl)
    doc = json.loads(wl.read_text(encoding="utf-8"))
    doc["notify"] = notify
    wl.unlink()
    userstore.DirStore(base).save(email, doc)


def test_monthly_users_mails_only_alerted_and_opted_in(tmp_path, monkeypatch):
    _user(tmp_path, "up@x.com", 260)            # +18% 이상 → 알림, 메일 받음
    _user(tmp_path, "same@x.com", 220)          # 현지가 그대로(환율 차이만) → 기준 이내일 수 있음
    _user(tmp_path, "off@x.com", 260, notify=False)  # 알림이지만 메일 끔
    sent = []
    monkeypatch.setenv("MAIL_USER", "sender@x.com")
    monkeypatch.setenv("MAIL_APP_PASSWORD", "abcd efgh")
    monkeypatch.setattr(mailer, "send", lambda msg, env=None: sent.append(msg))
    monkeypatch.setattr(monthly_users.report_html, "html_to_pdf", lambda h, p: False)  # PDF 없이도 메일은 간다
    stat = monthly_users.run(tmp_path, app_url="https://example.app", sample=True, today=date(2026, 11, 16))
    assert stat["users"] == 3 and stat["checked"] == 3 and stat["failed"] == 0
    to = [m["To"] for m in sent]
    assert "up@x.com" in to and "off@x.com" not in to
    body = next(m for m in sent if m["To"] == "up@x.com").get_content()
    assert "기준 초과" in next(m for m in sent if m["To"] == "up@x.com")["Subject"]
    assert "https://example.app" in body and "메일을 그만 받으려면" in body
    doc, _ = userstore.DirStore(tmp_path).load("up@x.com")
    assert doc["last_mail"] == "2026-11-16" and doc["items"][0]["checks"][-1]["checked_at"] == "2026-11-16"


def test_monthly_users_dry_run_sends_nothing(tmp_path, monkeypatch):
    _user(tmp_path, "up@x.com", 260)
    monkeypatch.setenv("MAIL_USER", "sender@x.com")
    monkeypatch.setenv("MAIL_APP_PASSWORD", "x")
    monkeypatch.setattr(mailer, "send", lambda msg, env=None: pytest.fail("메일을 보내면 안 됨"))
    stat = monthly_users.run(tmp_path, dry_run=True, sample=True, today=date(2026, 11, 16))
    assert stat["alerts"] == 1 and stat["mailed"] == 0


def test_mail_message_has_pdf():
    m = mailer.build_message("a@b.com", "제목", "본문", "s@x.com", b"%PDF-1.4", "alert.pdf")
    parts = [p.get_filename() for p in m.iter_attachments()]
    assert parts == ["alert.pdf"] and "수입 주류 원가 알림" in m["From"]
