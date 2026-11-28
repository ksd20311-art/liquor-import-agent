"""로그인한 사용자별 월간 알림 목록 보관.

사용자마다 파일 하나(users/<이메일 해시>.json)에 이메일·메일 수신 여부·후보 목록을 둔다.
- 웹앱: 비공개 GitHub 저장소(DATA_REPO, DATA_REPO_TOKEN)에 GitHub API로 읽고 쓴다.
- 매월 자동 확인(GitHub Actions): 그 저장소를 내려받은 폴더(USER_STORE_DIR)에서 바로 읽고 쓴다.
설정이 없으면 개인 저장 기능을 끄고, 웹앱은 접속별 임시 목록만 쓴다.
"""
import base64
import hashlib
import json
import os
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

MAX_ITEMS = 20  # 사용자 한 명이 등록할 수 있는 후보 수(공공 API 호출 한도 보호)
API = "https://api.github.com"


class StoreError(RuntimeError):
    pass


class Conflict(StoreError):
    """다른 곳(매월 자동 확인 등)에서 먼저 바뀌어 저장하지 못함."""


def user_key(email: str) -> str:
    """파일 이름에 이메일이 드러나지 않게 해시로 바꾼다."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:24]


def new_doc(email: str, name: str = "") -> dict:
    now = datetime.now().isoformat(timespec="seconds")
    return {"version": 1, "email": email.strip(), "name": name or "", "notify": True, "threshold_pct": 5.0,
            "items": [], "created_at": now, "updated_at": now, "last_mail": None}


class DirStore:
    """폴더에 바로 쓰는 보관소(매월 자동 확인, 시험용)."""

    def __init__(self, base):
        self.dir = Path(base) / "users"

    def load(self, email: str):
        p = self.dir / f"{user_key(email)}.json"
        if not p.exists():
            return None, None
        return json.loads(p.read_text(encoding="utf-8")), p.stat().st_mtime_ns

    def save(self, email: str, doc: dict, version=None):
        p = self.dir / f"{user_key(email)}.json"
        if version is not None and p.exists() and p.stat().st_mtime_ns != version:
            raise Conflict("목록이 다른 곳에서 먼저 바뀌었습니다.")
        self.dir.mkdir(parents=True, exist_ok=True)
        doc["updated_at"] = datetime.now().isoformat(timespec="seconds")
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        return p.stat().st_mtime_ns

    def delete(self, email: str):
        (self.dir / f"{user_key(email)}.json").unlink(missing_ok=True)

    def all_files(self):
        return sorted(self.dir.glob("*.json")) if self.dir.exists() else []


class GitHubStore:
    """비공개 GitHub 저장소에 GitHub API로 읽고 쓰는 보관소(웹앱)."""

    def __init__(self, repo: str, token: str):
        self.repo, self.token = repo.strip(), token.strip()

    def _call(self, method: str, path: str, body: dict = None):
        req = urllib.request.Request(f"{API}/repos/{self.repo}/contents/{path}", method=method,
                                     data=json.dumps(body).encode("utf-8") if body is not None else None,
                                     headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                                              "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "liquor-import-agent"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, {}
            if e.code in (409, 422):
                raise Conflict("목록이 다른 곳에서 먼저 바뀌었습니다.")
            if e.code in (401, 403):
                raise StoreError("개인 목록 저장소에 접근하지 못했습니다(DATA_REPO_TOKEN 권한이나 기한을 확인해 주세요).")
            raise StoreError(f"개인 목록 저장소 오류(HTTP {e.code}).")
        except OSError as e:
            raise StoreError(f"개인 목록 저장소에 연결하지 못했습니다({type(e).__name__}).")

    def load(self, email: str):
        code, j = self._call("GET", f"users/{user_key(email)}.json")
        if code == 404:
            return None, None
        return json.loads(base64.b64decode(j["content"]).decode("utf-8")), j["sha"]

    def save(self, email: str, doc: dict, version=None):
        doc["updated_at"] = datetime.now().isoformat(timespec="seconds")
        body = {"message": "update user list", "content": base64.b64encode(
            json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")).decode("ascii")}
        if version:
            body["sha"] = version
        _, j = self._call("PUT", f"users/{user_key(email)}.json", body)
        return j["content"]["sha"]

    def delete(self, email: str):
        _, sha = self.load(email)
        if sha:
            self._call("DELETE", f"users/{user_key(email)}.json", {"message": "delete user", "sha": sha})


def from_env(env: dict = None):
    """설정에 맞는 보관소. 없으면 None(개인 저장 기능 끔)."""
    env = env if env is not None else os.environ
    if env.get("DATA_REPO") and env.get("DATA_REPO_TOKEN"):
        return GitHubStore(env["DATA_REPO"], env["DATA_REPO_TOKEN"])
    if env.get("USER_STORE_DIR"):
        return DirStore(env["USER_STORE_DIR"])
    return None


# ---- 웹앱 로그인(Streamlit). 시험에서는 이 두 함수를 바꿔 끼운다 -----------------------
def auth_enabled(st) -> bool:
    try:
        return "auth" in st.secrets
    except Exception:  # secrets 파일이 없는 로컬 실행
        return False


def identity(st):
    """로그인한 사용자(이메일, 이름). 로그인하지 않았으면 None."""
    try:
        u = st.user
        if u.get("is_logged_in") and u.get("email"):
            return {"email": str(u.get("email")), "name": str(u.get("name") or "")}
    except Exception:
        pass
    return None
