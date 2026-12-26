# Comfy Remote

ComfyUI를 폰·PC 브라우저에서 편하게 쓰기 위한 프론트 + 백엔드입니다.

> 🤖 **이 프로젝트는 Anthropic의 AI [Claude](https://claude.ai)로 만들었어요.**
> 코드, 화면, 설정 마법사, 업데이터, 문서, 릴리스 빌드까지 대부분을 Claude가 작성했고, 기획·방향 결정·테스트는 사람이 했어요.

<p align="center"><img src="docs/images/main-pc.png" alt="생성 화면" width="760"></p>

**바로 쓰기:** [Releases](https://github.com/Nitrine/comfy-remote/releases/latest)에서 zip을 받아 풀고 `Comfy Remote 시작.bat`을 실행하세요.
FastAPI 프로세스 하나가 웹 화면, API, 진행률 중계를 맡아요.

```
폰/PC 브라우저 ─→ Comfy Remote (FastAPI, :8190) ─→ ComfyUI (:8188)
                   ├ 워크플로 등록부 (workflows/*.json + *.map.json)
                   ├ 작업 기록 (SQLite) · 썸네일 캐시 · 갤러리
                   └ 게임 모드 (모델 내리기 / ComfyUI 종료)
```

## 1. 설치

**친구에게 줄 때·그냥 쓰고 싶을 때:** [Releases](https://github.com/Nitrine/comfy-remote/releases)에서 `ComfyRemote-…-win64.zip`을 받아 풀고
`Comfy Remote 시작.bat`을 실행하면 돼요. 파이썬이 들어 있고, 처음 설정 화면이 열려요.
zip은 `python scripts/build_portable.py`로 만들고, 버전(`pyproject.toml`, `comfy_remote/__init__.py`, `docs/release-notes.md`)을 올린 PR을 main에 병합하면 GitHub Actions가 만들어 태그와 릴리스까지 내요.

**소스에서 실행:**

1. Python 3.11 이상을 설치해요. 설치할 때 "Add to PATH"를 체크하세요.
   ComfyUI의 파이썬 환경과는 **따로** 씁니다.
2. 이 폴더를 SSD의 원하는 곳에 둡니다. 예: `F:\comfy-remote`
3. `run.bat`을 실행해요. 처음 실행할 때 가상환경(.venv)을 만들고 패키지를 설치해요.
4. `config.toml`이 없으면 브라우저에 **처음 설정** 화면(`http://127.0.0.1:8190/setup.html`)이 열려요.
   6단계를 따라가면 `config.toml`이 만들어지고 바로 다시 켜져요.
   - 연결: 이 PC의 ComfyUI(:8188, :8000)를 찾아요. 켤 때 ComfyUI도 같이 켜도록 실행 파일을 고를 수 있어요.
   - 갤러리: ComfyUI output 폴더(자동), 썸네일 위치, 예전 그림 불러오기
   - 워크플로: 기본 그림 생성(체크포인트 선택), 그림 편집(필요 모델 확인), 내 워크플로 올리기
   - 접속: 같은 와이파이 폰 접속(비밀번호 + QR), 새 버전 확인
5. 나중에 바꾸려면 생성 화면 위쪽의 **설정** 버튼을 눌러요. 이 PC에서 열 때만 보여요.
   손으로 고치고 싶다면 `config.example.toml`을 참고해서 `config.toml`을 직접 써도 돼요.

리눅스에서는:

```
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m comfy_remote
```

## 2. 워크플로 등록

워크플로 하나당 파일 두 개를 `workflows/` 폴더에 둡니다.

| 파일 | 내용 |
|---|---|
| `wai.json` | ComfyUI에서 **Export (API)** 로 저장한 파일 |
| `wai.map.json` | 프롬프트·시드·해상도 등이 몇 번 노드에 있는지 적은 매핑 |

가장 쉬운 방법은 **관리** 탭(또는 생성 화면 위쪽 워크플로 버튼 줄의 **+**)에서 JSON을 올리는 거예요. 이름 바꾸기, 숨기기, 목록에서 빼기도 관리 탭에서 해요.
`workflows` 폴더에 JSON만 넣어 둬도 돼요. 둘 다 매핑 초안을 알아서 만들고, 재시작 없이 바로 목록에 나타나요.

명령으로 직접 만들 수도 있어요. 아래 명령을 실행하면 노드를 추적해서 초안을 만들어 줘요.

```
.venv\Scripts\python -m comfy_remote.inspect workflows\wai.json
```

노드 목록과 자동으로 찾은 매핑이 출력되고, `wai.map.json`이 생성돼요.
열어서 아래 항목만 손보면 됩니다.

- `name`: 화면에 보일 이름 (예: `"WAI-Illustrious"`)
- `upscale`: 최종 배율 (하이레스 1.5 × 모델 업스케일 4 × 0.5 = `3`)
- `presets`: 프리셋 목록. 고정 태그 노드(문자열 연결의 `string_a`)가 있으면 `fixed` 값이 거기 들어가요.
  고정 태그 노드가 없으면 `fixed`를 프롬프트 앞에 자동으로 붙여요.

```json
"presets": {
  "anime": { "label": "애니풍", "fixed": "masterpiece, best quality, 2d, anime coloring, thick outlines" },
  "flat":  { "label": "플랫",   "fixed": "masterpiece, best quality, flat color, anime coloring, colorful" },
  "bg":    { "label": "배경",   "fixed": "masterpiece, best quality, scenery, no humans, detailed background" },
  "nsfw":  { "label": "NSFW",   "fixed": "masterpiece, best quality", "nsfw": true }
}
```

`"nsfw": true`인 프리셋은 화면에 붉은 표시가 붙어요. 확장 기능(예: 디스코드 봇)이 이 표시를 보고 따로 다룰 수 있어요.

매핑에 쓸 수 있는 입력 이름: `prompt`, `fixed`, `negative`, `seed`, `width`, `height`, `batch`,
`prefix`, `image`, `denoise`, `steps`, `cfg`.
한 이름에 노드 여러 개를 지정할 수도 있어요. 예를 들어 하이레스용 KSampler가 두 개면 `seed`가 목록이 돼요.

워크플로를 고친 뒤에는 Export (API)로 다시 저장하고, 서버를 재시작하거나
`http://127.0.0.1:8190/api/workflows/reload`에 POST를 보내면 다시 불러와요.
매핑에 문제가 있으면 화면 위쪽 워크플로 버튼에 마우스를 올렸을 때, 그리고 서버 로그에 표시돼요.

## 3. 폰에서 접속 (Tailscale)

```
tailscale serve --bg --https=8445 http://127.0.0.1:8190
```

폰에서 `https://<PC이름>.<tailnet>.ts.net:8445`를 열고, 사파리 공유 버튼에서 **홈 화면에 추가**를 누르면 앱처럼 쓸 수 있어요.
공유기 내부망에서도 직접 쓰려면 설정 화면의 **접속** 단계에서 "같은 와이파이의 폰에서도 접속"을 켜요.
`host`가 `"0.0.0.0"`이 되고, 이 PC 밖에서 열 때는 비밀번호를 한 번 물어요(이 PC에서 여는 건 안 물어요).
Windows가 방화벽을 물어보면 허용하거나, 직접 열어요.

```powershell
New-NetFirewallRule -DisplayName "Comfy Remote 8190" -Direction Inbound -Protocol TCP -LocalPort 8190 -Action Allow -Profile Private -RemoteAddress LocalSubnet
```

## 4. 태그 자동완성 (선택)

`comfy_remote/static/tags.csv`가 있으면 프롬프트 입력 중에 단보루 태그를 추천해요.
a1111 tagcomplete 확장의 `danbooru.csv`를 받아서 `comfy_remote/static/tags.csv`라는 이름으로 넣으면 됩니다.
형식은 `태그,분류,게시물수,...`예요.

## 5. 편집 (원본 사진 + 지시문)

`kind`가 `"edit"`인 워크플로(예: `my_edit.json` + `my_edit.map.json`)가 등록돼 있으면 편집 화면이 켜져요.
폰에서는 하단 **편집** 탭, PC에서는 위쪽 **생성 | 편집** 전환이에요.

- **원본 고르기:** "사진 선택"으로 폰 사진을 올리거나, 결과 화면의 **이 결과로 편집** 버튼으로 방금 뽑은 그림을 원본으로 보낼 수 있어요.
  올린 사진은 ComfyUI의 `input` 폴더에 저장되고, 화면에는 1024px 미리보기만 띄워요.
- **지시문:** 영어로, "바꿀 것 → 바뀐 결과를 구체적으로 → 유지할 것" 순서로 써요. 칩을 누르면 틀이 들어가고 `[ ]` 부분이 선택돼요.
- 편집 매핑에는 `prompt`, `image`, `seed`, `prefix`가 필요해요.

## 6. 게임 모드

화면 오른쪽 위의 **게임 모드** 버튼을 누르면:

- 진행 중인 작업을 취소하고, ComfyUI의 모델을 VRAM에서 내려요 (`/free`).
- `launch_cmd`가 설정돼 있으면 ComfyUI 프로세스까지 종료해요. 백엔드만 남고 수십 MB 수준이에요.
- 다시 누르면 해제돼요. `launch_cmd`가 있으면 ComfyUI를 다시 띄워요.

`launch_cmd`를 비워두면(Desktop 앱을 계속 쓰는 경우) 모델만 내리고 프로세스는 그대로 둬요.
또 `idle_unload_minutes` 동안 생성이 없으면 자동으로 모델을 내려요.

**켜질 때 기본 상태:** 관리 탭 → 설정에서 `생성 준비`(기본)와 `게임 모드` 중에 골라요. `data/start-mode.json`에 저장돼요.

- Comfy Remote가 켜질 때 적용돼요. 앱 안 업데이트나 설정 저장으로 스스로 다시 켜질 때는 하던 상태를 이어 가요.
- `wol_mac`으로 다른 PC를 깨워 쓰는 경우에는 그 PC가 켜질 때(ComfyUI가 25초 넘게 응답이 없다가 돌아올 때, 절전에서 깨어날 때 포함)도 적용돼요.
- `게임 모드`가 기본이어도 PC가 꺼져 있으면 게임 모드를 풀어 두니, 생성을 누르면 PC를 깨워서 그려요. 이렇게 깨운 PC에는 게임 모드를 걸지 않아요. **깨우기** 버튼으로 켠 PC에는 걸어요.
- 생성 중이거나 확장 기능이 생성을 막고 있으면(예: LLM 사용 중) 끊지 않고 넘어가요.

## 7. 시작프로그램 등록

처음 한 번 `run.bat`으로 설치가 끝난 뒤, `run-hidden.vbs`의 바로가기를
`shell:startup` 폴더에 넣으면 콘솔 창 없이 부팅 때 켜져요.
이때 로그는 `logs/app.log`에 쌓여요.

## 8. 장면 칸

생성 화면의 프롬프트는 **고정(프리셋) → 캐릭터 → 자세 / 상황 / 배경** 으로 나뉘어 있어요.
자세·상황·배경은 탭으로 바꿔가며 쓰고, 내용이 있는 탭엔 점이 켜지고 나머지 칸은 아래에 한 줄씩 보여요. Anima 에선 **문장** 탭(영어 문장)이 하나 더 생겨요.
생성할 때 `자세, 상황, 배경` 순서로 합치고 Anima 는 그 뒤에 `. 문장` 을 붙여요.

## 9. 고정 프롬프트(프리셋) 편집

생성 화면의 자물쇠 줄 오른쪽 연필 버튼을 누르면 지금 프리셋의 이름과 고정 프롬프트를 고칠 수 있어요.
**+ 새 프리셋** 으로 새로 만들 수도 있어요 (지금 프리셋의 고정 프롬프트에서 시작).

- 고친 내용은 `data/presets.json` 에 저장되고 map.json 은 그대로예요. 워크플로를 다시 내보내도 안 날아가요
- 고친 프리셋은 이름 옆에 점이 붙고, 편집 창의 **기본값으로** 를 누르면 map.json 값으로 돌아가요
- **부정 추가** 칸에 적은 태그는 그 프리셋을 골랐을 때만 부정 프롬프트 뒤에 붙어요 (자물쇠 줄에 빨간 글씨로 보여요)
- 직접 만든 프리셋만 NSFW 표시를 켜고 끌 수 있어요. 기본 프리셋의 NSFW 여부는 map.json 에서만 바꿔요
- 편집 창에서 Ctrl+Enter = 저장, Esc = 닫기

## 10. 캐릭터 저장 칸

생성 화면의 **캐릭터** 줄에서 **+ 캐릭터** 로 이름과 캐릭터 태그(이름·작품·머리·눈·기본 옷)를 저장해 두고 칩으로 골라 써요.
고르면 프롬프트 칸엔 장면(포즈·표정·배경)만 쓰면 되고, 생성할 때 캐릭터 태그가 앞에 붙어요.

- 순서: 프리셋 고정 프롬프트 → 캐릭터 태그 → 장면. 장면 쪽에 같은 태그(1girl 등)가 또 있으면 한 번만 들어가요
- 한 번만 쓸 캐릭터는 **직접 입력** 칩을 누르고 태그를 적으면 돼요 (저장 안 됨, 마음에 들면 "이 태그로 캐릭터 저장해두기")
- 캐릭터가 9명 이상이면 최근에 생성한 캐릭터만 두 줄로 보이고 나머지는 **전체 보기**에 있어요. 이름·태그로 찾기, 즐겨찾기(☆), 편집·삭제를 여기서 해요
- 전체 보기의 작품 묶음은 태그의 괄호에서 가져와요 (`kayoko (blue archive)` → blue archive). 괄호가 없으면 **기타**로 가요
- 저장 위치는 `data/characters.json`, 모든 생성 워크플로에서 같이 써요

## 11. 원본 사본 보관 (백엔드를 다른 기기로 분리할 때)

백엔드를 라즈베리파이처럼 ComfyUI가 없는 기기에서 돌릴 때 쓰는 기능이에요. `[paths]` 에 `store_dir = "originals"` 를 적으면:

- 생성이 끝날 때마다 원본 PNG를 ComfyUI에서 받아 `store_dir` 에 같은 폴더 구조로 보관해요 (ComfyUI 쪽 output 폴더에도 그대로 남아서 두 군데에 저장돼요).
- 웹 화면·원본 열기·즐겨찾기은 전부 이 사본에서 읽어요. ComfyUI PC가 꺼져 있어도 지난 결과를 다 볼 수 있어요.
- 받기에 실패하면 1분마다 다시 시도해요 (3번까지). 남은 공간이 `store_warn_gb` 보다 적으면 상단에 "저장공간 부족" 이 떠요.
- 기능을 켜기 전에 만든 결과는 한 번에 받을 수 있어요 (ComfyUI PC가 켜져 있어야 해요):

```
.venv/bin/python -m comfy_remote.sync --dry-run   # 몇 개 빠졌는지
.venv/bin/python -m comfy_remote.sync             # 받기
```

예전 버전을 리눅스에서 쓰다가 `store_dir` 안에 `remote\wai\2026-12-11` 처럼 `\` 가 이름에 그대로 들어간 폴더가 생겼다면
지금 버전은 그 자리도 그대로 읽어요. 진짜 하위 폴더로 정리하려면:

```
.venv/bin/python -m comfy_remote.sync --fix-paths --dry-run   # 몇 개 옮길지
.venv/bin/python -m comfy_remote.sync --fix-paths             # 옮기기
```

## 12. 꺼진 ComfyUI 켜기 (launch_cmd · WOL)

- **같은 PC**: `[comfy] launch_cmd` 에 ComfyUI 실행 명령을 적으면, 생성 요청이 왔는데 ComfyUI가 꺼져 있을 때 직접 띄워요.
- **다른 PC (WOL)**: 백엔드를 파이 같은 다른 기기에서 돌리고 ComfyUI PC를 절전시켜 둘 때, `wol_mac` 을 적으면
  생성 요청 때 매직 패킷을 보내고 ComfyUI가 응답할 때까지(최대 `wake_timeout` 초) 기다렸다가 작업을 보내요.
  상단 상태에 "AI서버 자는 중 · 생성하면 깨움" / "AI서버 깨우는 중…" 이 뜨고, 상태 옆 **깨우기** 버튼으로 미리 깨울 수도 있어요.

## 13. 확장 기능 붙이기

코어는 생성·편집·갤러리만 알아요. 대시보드나 디스코드 봇 같은 기능은 **별도 패키지에서 확장으로** 붙여요.

```python
from comfy_remote.__main__ import run
from comfy_remote.app import create_app, setup_logging
from comfy_remote.config import load_config
from comfy_remote.ext import Extension

class Hello(Extension):
    name = "hello"
    scripts = ["/hello/hello.js"]          # 생성 화면이 불러올 스크립트

    def setup(self, core):
        @core.app.get("/api/hello")
        async def hello():
            return {"active": len(core.jobs.active_jobs())}
        core.jobs.state_providers.append(lambda: {"hello": True})

setup_logging()
cfg = load_config()
run(cfg, create_app(cfg, extensions=[Hello()]))
```

- 백엔드 끼어들기 자리: `core.jobs.submit_guards`(생성 막기), `game_mode_hooks`, `state_providers`,
  `hidden_sources`(웹에서 숨길 작업 출처), `core.state_refreshers`
- 확장 설정은 `config.toml` 에 자기 섹션을 만들고 `cfg.section("이름")` 으로 읽어요. 코어는 모르는 섹션을 무시해요
- 프론트는 전역 `CR` 객체로 버튼·칸·상태 문구를 붙여요 (`comfy_remote/static/app.js` 맨 아래 설명 참고)
- `create_app(..., ui_path="/comfy")` 로 생성 화면을 다른 주소에 두고 첫 화면을 확장이 쓸 수도 있어요

## 폴더 구조

```
comfy_remote/          백엔드 (app.py, jobs.py, comfy.py, workflows.py, characters.py, db.py, inspect.py, sync.py, ext.py,
                       setup.py 처음 설정, auth.py 비밀번호, update.py 새 버전 확인, startmode.py 켜질 때 기본 상태)
comfy_remote/static/   프론트 (index.html, app.js, style.css, setup.*, login.html)
comfy_remote/templates/ 설정 화면이 복사해 주는 워크플로 견본 (basic)
workflows/             *.json + *.map.json (내 워크플로를 여기에)
cache/                 썸네일·미리보기·편집 원본 미리보기 WebP (자동 생성, SSD 권장)
data/                  remote.db(작업 기록), presets.json, characters.json
logs/                  comfyui.log, app.log
```

설정·데이터 폴더는 실행한 폴더 기준이에요. 다른 곳에 두려면 환경변수 `COMFY_REMOTE_HOME` 을 지정하세요.

## 만든 방법

이 프로젝트는 Anthropic의 AI **Claude**(Claude Code)로 만들었어요.
기능 아이디어와 방향은 사람이 정하고, 코드 작성·테스트·문서·릴리스 작업은 Claude가 맡았어요.
커밋 메시지의 `Co-Authored-By: Claude` 줄이 Claude가 함께 작성한 커밋이에요.
