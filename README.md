# Yang's Painting House (Moms-painting)

어머니가 취미로 그리신 그림을, 보고 그린 사진·풍경과 함께 **날짜별로** 모으고
그림마다 **보완할 점 피드백**을 받는 프로그램이에요.

- 휴대폰으로 그림 사진과 참고 사진을 찍어 **저장하기**만 누르면 이 저장소에 날짜별로 쌓여요.
- 저장하면 1~2분 뒤 Claude가 그림을 보고 피드백을 달아 줘요.
  잘된 점, 이렇게 하면 더 좋아지는 점(구도·색·명암·원근·형태·붓질), 참고 사진과의 비교,
  지난 그림보다 나아진 점, 다음에 해 볼 연습, 응원 한마디.
- 글씨 크기는 설정에서 **보통 / 크게 / 아주 크게**로 바꿀 수 있어요.

## 저장 방식

```
entries/
  2026-12-13-a1b2/          ← 그린 날짜 + 짧은 구분 글자
    painting.jpg            ← 그린 그림 (긴 변 1800px로 줄여 저장)
    thumb.jpg               ← 목록용 작은 그림
    reference-1.jpg …       ← 보고 그린 사진·풍경 (최대 4장)
    entry.json              ← 날짜, 제목, 재료, 메모
    feedback.json           ← Claude 피드백 (자동으로 생김)
data/index.json             ← 전체 목록 (앱이 이 파일 하나만 읽어요)
```

## 처음 한 번 설정

### 1. 피드백용 Anthropic API 키 넣기
저장소 **Settings → Secrets and variables → Actions → New repository secret**
- Name: `ANTHROPIC_API_KEY`
- Secret: Claude Console(console.anthropic.com)의 API Keys에서 만든 키

키는 GitHub 비밀값에만 있고, 휴대폰에는 저장되지 않아요.
모델을 바꾸려면 같은 화면 **Variables** 탭에 `FEEDBACK_MODEL`을 넣어요 (기본 `claude-opus-5-5`).

### 2. 앱용 GitHub 열쇠(토큰) 만들기
GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens → Generate new token**
- Repository access: **Only select repositories → Moms-painting**
- Repository permissions
  - **Contents: Read and write** (그림 저장)
  - **Actions: Read and write** (피드백 다시 받기 버튼)
- 만료일은 넉넉하게(예: 1년) 잡아요.

앱의 **⚙️ 설정 → 열쇠(토큰)** 에 붙여 넣고 **저장하고 연결 확인**을 누르면 끝이에요.
토큰은 그 휴대폰 브라우저에만 저장돼요.

### 3. 앱 주소 켜기 (GitHub Pages)
**Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: main / (root) → Save**
1~2분 뒤 주소가 생겨요: `https://jaewoonahn-hrnews.github.io/Moms-painting/`

> 이 저장소는 **공개 저장소**라서 그림·참고 사진·메모·피드백을 누구나 볼 수 있어요.
> 가족은 토큰 없이도 주소만 열면 그림과 피드백을 볼 수 있고, **올리기·지우기는 토큰을 넣은 휴대폰에서만** 돼요.

### 4. 구글 드라이브 "엄마그림" 폴더 저장과 댓글 (Apps Script 하나로)
새 그림을 올리면 그림 사진과 참고 사진이 재운 님 구글 드라이브 **엄마그림** 폴더에 새 파일로 저장돼요.
파일 이름은 `날짜_제목_구분글자_그림.jpg`, `…_참고1.jpg` 이고, 재료·메모는 파일 설명에 들어가요.
같은 Apps Script가 그림 밑 **댓글**도 받아서 엄마그림 폴더 안 구글 시트 `Yang's Painting House 댓글`에 모아요.
구글 계정 비밀번호나 열쇠는 저장소에 두지 않고, 재운 님 계정에서 도는 작은 Apps Script가 저장해요.

1. [script.google.com](https://script.google.com) → **새 프로젝트** → 이름: `Yang's Painting House`
2. 저장소의 `google/drive-upload.gs` 내용을 통째로 붙여 넣고, 맨 위 두 비밀번호를 서로 다르게 바꾼 뒤 저장
   - `UPLOAD_KEY`: 사진 저장용 (GitHub 비밀값에 넣어요)
   - `ADMIN_KEY`: 댓글 지우기용 (재운 님 휴대폰 앱 설정에만 넣어요)
3. 위쪽 함수 고르는 곳에서 **확인하기** → **실행** → 구글 권한 허용
   (실행 기록에 엄마그림 폴더와 댓글 시트 주소가 보이면 성공)
4. **배포 → 새 배포 → 유형: 웹 앱**
   - 다음 사용자 인증 정보로 실행: **나**
   - 액세스 권한이 있는 사용자: **모든 사용자**
   - **배포** → 나오는 **웹 앱 URL**(…/exec)을 복사
5. 이 저장소 **Settings → Secrets and variables → Actions → New repository secret** 두 개
   - `GDRIVE_SCRIPT_URL` = 4번의 웹 앱 URL
   - `GDRIVE_UPLOAD_KEY` = 2번에 넣은 비밀번호
6. 휴대폰 앱 **⚙️ 설정 → 댓글**에서
   - **댓글 주소**에 4번의 웹 앱 URL을 넣고 **댓글 주소 저장** (토큰이 있는 휴대폰에서 한 번만, 저장소 `data/site.json`에 들어가요)
   - 재운 님 휴대폰에서만 **댓글 관리 비밀번호**에 `ADMIN_KEY` 를 넣고 저장 → 댓글 옆에 지우기 단추가 생겨요
7. 이미 올린 그림까지 한 번에 옮기려면 **Actions → 구글 드라이브에 사진 저장 → Run workflow**
   (이미 있는 파일은 건너뛰어요)

> 웹 앱 주소와 비밀번호를 아는 사람만 이 폴더에 사진을 넣을 수 있어요. 폴더와 댓글 시트는 누구에게도 공유되지 않아요.
> 댓글은 홈페이지를 보는 누구나 이름만 적고 남길 수 있어요. 막아 두는 것: 이름 20자·댓글 500자 넘는 글, 인터넷 주소가 든 글,
> 같은 글 되풀이, 10분에 30개가 넘는 댓글, 로봇이 채우는 숨은 칸. 시트에서 직접 줄을 지우거나 F열에 아무 글자나 적어도 숨겨져요.
> Apps Script 코드를 고치면 **배포 → 배포 관리 → 수정 → 새 버전**으로 다시 배포해야 반영돼요.

### 5. 휴대폰 홈 화면에 두기
- **아이폰**: 사파리에서 주소 열기 → 공유 버튼(□↑) → 홈 화면에 추가
- **안드로이드**: 크롬에서 주소 열기 → 메뉴(⋮) → 홈 화면에 추가

## 화면 구성
- **첫 화면**: 어머니 초상, **＋ 새 그림 올리기**(토큰이 있는 휴대폰에만 보여요)와 **🖼 갤러리** 두 단추, 오늘의 추천 풍경, 최근 그림 4점
- **갤러리**: 올린 그림을 달별로 모아 보기. 댓글이 있으면 💬 숫자가 붙어요
- **그림 보기**: 그림·참고 사진, 메모, 댓글(이름 적고 남기기), 선생님 피드백.
  피드백 다시 받기·그림 지우기는 토큰이 있는 휴대폰에서만 보여요

## 오늘의 추천 풍경
- 매일 아침 6시(한국 시간)에 [위키미디어 공용](https://commons.wikimedia.org)의 **추천 사진(Featured pictures)** 가운데 풍경 사진 한 장을 골라 첫 화면에 보여 줘요.
- 가입이나 따로 받을 키가 없어요. 자유 이용 허락(CC BY, CC BY-SA, CC0, 퍼블릭 도메인) 사진만 고르고, 사진 아래에 찍은 사람·이용 허락·원본 링크를 함께 적어요(이용 허락이 요구하는 표시).
- `ANTHROPIC_API_KEY` 비밀값이 있으면 Claude가 사진을 보고 그리기 좋은 이유, 구도, 쓸 색, 난이도, 그리는 순서를 써 주고, 그림으로 그리기 어려운 사진은 건너뛰어요. 키가 없으면 사진만 보여 줘요.
- 오늘 사진을 바꾸고 싶으면 Actions → **오늘의 추천 풍경** → Run workflow 에서 "오늘 추천을 다른 사진으로 바꾸기"를 켜고 실행해요.
- 한 번 추천한 사진은 다시 고르지 않아요 (`data/landscape/history.json`).

## 쓰는 순서 (어머니용)
1. **＋ 새 그림 올리기**
2. ① 그린 그림 사진 찍기 → ② 보고 그린 사진·풍경 (있으면) → ③ 날짜 → ④ 제목 → ⑤ 재료 → ⑥ 메모
3. **저장하기** → 그림 화면이 열리고 1~2분 뒤 피드백이 저절로 나타나요.
4. 그림 화면에서 **사진과 나란히**를 누르면 보고 그린 사진과 함께 볼 수 있어요.
5. 피드백이 마음에 들지 않으면 **피드백 다시 받기**를 눌러요.

## 파일 구성
- `index.html` — 앱 (목록 · 새 그림 · 그림 보기 · 설정)
- `manifest.webmanifest`, `*.png` — 홈 화면용
- `scripts/feedback.py` — 피드백 만들기 (Claude API)
- `.github/workflows/feedback.yml` — 새 그림이 올라오면 피드백 자동 실행, 수동으로 다시 받기
- `scripts/drive_upload.py`, `.github/workflows/drive-backup.yml` — 새 사진을 구글 드라이브 엄마그림 폴더에 저장
- `google/drive-upload.gs` — 재운 님 구글 계정에 붙여 넣는 Apps Script (드라이브 저장 + 댓글)
- `data/site.json` — 댓글 주소
- `scripts/daily_landscape.py`, `.github/workflows/daily-landscape.yml` — 오늘의 추천 풍경 고르기
- `assets/mom-portrait.jpg` — 첫 화면 어머니 초상
