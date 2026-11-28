# 개인 맞춤(로그인·내 목록·월간 메일) 설정 안내

웹앱에 구글 로그인을 붙여, 사람마다 자기 후보 목록을 저장하고 매월 1일 기준(±5%)을 넘은 후보가 있으면 메일(알림 리포트 PDF 첨부)을 받게 한다.

| 구성 | 쓰는 것 | 비용 |
|---|---|---|
| 로그인 | Streamlit 내장 구글 로그인(`st.login`) + Google Cloud OAuth 클라이언트 | 무료 |
| 내 목록 보관 | 비공개 GitHub 저장소 `liquor-agent-data`의 `users/<이메일 해시>.json` | 무료 |
| 매월 확인·메일 | GitHub Actions(`.github/workflows/monthly_alert.yml`) + Gmail 앱 비밀번호 | 무료 |

설정이 하나라도 없으면 그 기능만 꺼지고 나머지는 그대로 동작한다(로그인 설정이 없으면 지금처럼 접속별 목록).

## 1. 개인 목록 저장소 만들기
1. github.com 오른쪽 위 **+ → New repository**
2. Repository name `liquor-agent-data`, **Private** 선택, **Add a README file** 체크 → Create repository

## 2. 저장소 접근 토큰 만들기
1. GitHub 프로필 → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**
2. Token name `liquor-agent-data`, Expiration은 학기 이후 날짜(Custom)
3. Repository access: **Only select repositories → liquor-agent-data**
4. Permissions → Repository permissions → **Contents: Read and write**
5. Generate token → 나온 값(`github_pat_…`)을 복사해 둔다(다시 볼 수 없음)

## 3. Gmail 앱 비밀번호 만들기(메일 보내는 계정)
1. myaccount.google.com → 보안 → **2단계 인증**을 켠다(이미 켜져 있으면 생략)
2. myaccount.google.com/apppasswords → 앱 이름 `liquor-alert` → 만들기
3. 나온 16자리를 복사해 둔다

## 4. 구글 로그인 클라이언트 만들기
1. console.cloud.google.com → 위쪽 프로젝트 선택 → **새 프로젝트** `liquor-agent`
2. 메뉴 **Google 인증 플랫폼(Google Auth Platform)** → 시작하기: 앱 이름 `수입 주류 원가 리포트`, 지원 이메일, 대상 **외부(External)**, 연락처 이메일 → 만들기
3. **클라이언트 → 클라이언트 만들기**: 유형 **웹 애플리케이션**, 승인된 리디렉션 URI에
   `https://liquor-import-agent-jsva7hnlshzmxgib5uqfpk.streamlit.app/oauth2callback` → 만들기
4. 클라이언트 ID와 클라이언트 보안 비밀번호를 복사해 둔다(JSON 다운로드 권장)
5. **대상(Audience) → 앱 게시(Publish app)** → 프로덕션. 이메일·이름만 쓰므로 구글 검토 없이 누구나 로그인할 수 있다
   (게시하지 않으면 「테스트 사용자」에 넣은 사람만 로그인됨)

## 5. Streamlit Secrets
share.streamlit.io → 앱 ⋮ → Settings → Secrets를 아래처럼 바꾼다. **위쪽 네 줄은 반드시 `[auth]`보다 위에** 둔다.
`cookie_secret`은 아무 긴 임의 문자열이면 된다(명령 창에서 `python -c "import secrets; print(secrets.token_urlsafe(32))"`).

```toml
DATA_GO_KR_KEY_FX = "…"
DATA_GO_KR_KEY_TRADE = "…"
DATA_REPO = "ksd20311-art/liquor-agent-data"
DATA_REPO_TOKEN = "github_pat_…"

[auth]
redirect_uri = "https://liquor-import-agent-jsva7hnlshzmxgib5uqfpk.streamlit.app/oauth2callback"
cookie_secret = "임의의 긴 문자열"
client_id = "….apps.googleusercontent.com"
client_secret = "…"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

## 6. GitHub Actions Secrets (웹앱 저장소 liquor-import-agent)
Settings → Secrets and variables → Actions → New repository secret. **따옴표 없이** 값만 넣는다.

| Name | 값 |
|---|---|
| `DATA_GO_KR_KEY_FX` | 공공데이터포털 키 |
| `DATA_GO_KR_KEY_TRADE` | 공공데이터포털 키 |
| `DATA_REPO_TOKEN` | 2번 토큰 |
| `MAIL_USER` | 메일을 보낼 Gmail 주소 |
| `MAIL_APP_PASSWORD` | 3번 16자리 |

## 7. 확인
1. 웹앱 Reboot → 「월간 변동 알림」 탭의 **구글로 로그인** → 로그인 후 「내 후보 목록 · 이메일로 로그인」이 보이면 성공
2. 후보 하나를 리포트로 만들고 [월간 알림에 등록] → 「월간 변동 알림」 탭에서 새 현지가를 크게 바꿔(예: 220 → 260) [변동 확인하고 알림 리포트 만들기]
3. `liquor-agent-data` 저장소에 `users/…json` 파일이 생겼는지 확인
4. 웹앱 저장소 Actions → **월간 변동 알림 → Run workflow** → 초록 체크 → 메일함에 「[수입 주류 원가 알림]」 메일과 PDF 첨부 확인

## 개인정보
- 저장: 구글 계정 이메일·이름, 등록 후보와 확인 기록, 메일 수신 여부. 파일 이름은 이메일 해시라 이메일이 드러나지 않는다.
- 보관 위치: 운영자의 비공개 저장소. Actions 기록(공개)에는 건수만 출력한다.
- 사용자는 「매월 알림 메일 받기」를 끌 수 있고, 「내 정보 관리 → 내 정보 모두 지우기」로 파일을 지울 수 있다.
- 한 사람당 후보 20건까지(공공 API 호출 한도 보호). 같은 주·같은 통화 환율은 한 번만 조회한다.
