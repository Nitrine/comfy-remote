<p align="center">
  <img src="https://github.com/Nitrine/comfy-remote/raw/v1.0.0/docs/images/main-pc.png" alt="Comfy Remote 생성 화면" width="860">
</p>

<p align="center"><b>ComfyUI를 프롬프트 한 줄로.</b> PC 브라우저와 폰에서 그리고, 만든 그림은 갤러리에 모여요.</p>

## 🛠 1.2.1에서 고친 점

- ComfyUI가 다른 PC에 있을 때, 그 PC를 빠르게 재부팅하거나 깨운 직후에 재부팅하면 기본 상태인 게임 모드가 걸리지 않던 문제를 고쳤어요.

## 🆕 1.2.0에서 바뀐 점

- **켜질 때 기본 상태.** 관리 탭 → 설정에서 `생성 준비`와 `게임 모드` 중 무엇으로 시작할지 골라요. 게임할 때가 더 많은 PC라면 게임 모드로 두고, 그릴 때만 해제하면 돼요.
- 앱 안 업데이트나 설정 저장으로 다시 켜질 때는 하던 상태를 이어 가요. 예전에는 게임 모드가 풀렸어요.
- ComfyUI가 다른 PC에 있고 WOL로 깨워 쓴다면, 그 PC가 켜질 때도 기본 상태를 적용해요. 생성을 눌러서 깨운 PC에는 게임 모드를 걸지 않아요.

## 🛠 1.1.2에서 고친 점

- 같은 그림의 미리보기를 동시에 여러 번 열 때 가끔 미리보기가 안 뜨던 문제를 고쳤어요.
- 관리 탭 업데이트 안내를 실행 방식(zip판·소스 폴더·서버)에 맞게 보여 줘요.
- 1.1.0 이상을 쓰고 있다면 관리 탭의 **지금 업데이트**로 받으면 돼요.

## 🛠 1.1.1에서 고친 점

- **ComfyUI 창이 보여요.** Comfy Remote가 ComfyUI를 켤 때 이제 ComfyUI 콘솔창이 따로 떠요. 예전에는 창 없이 켜져서 꺼진 줄 알고 ComfyUI를 또 켜면 `comfyui.db already in use` 오류가 났어요.
- 창을 숨기고 싶으면 **관리 탭 → 설정 → ComfyUI 콘솔창 숨기기**를 켜면 돼요.

## 🆕 1.1.0에서 바뀐 점

- **관리 탭.** 하단에 관리 탭이 생겼어요. 워크플로 추가·이름 바꾸기·숨기기·삭제, 폰으로 열기(QR·주소), 폰 비밀번호 바꾸기, 업데이트 확인, 처음 설정 다시 하기가 한곳에 모였어요.
- **앱 안에서 업데이트.** 다음 버전부터는 관리 탭의 **지금 업데이트**만 누르면 돼요. 새 버전을 받아 바꿔 끼우고 저절로 다시 켜지고, 설정·기록·워크플로는 그대로예요. 새 버전이 안 켜지면 예전 버전으로 되돌려요.
- **워크플로 바로 추가.** ComfyUI에서 내보내기(API)로 저장한 JSON을 올리거나 `workflows` 폴더에 넣기만 하면 재시작 없이 바로 써요.
- **폰으로 열기.** 폰에서 찍을 QR과 접속 주소를 보여 줘요.

> **1.0.0을 쓰고 있었다면** 이번 한 번만 직접 바꿔 주세요. 새 zip을 풀고, 예전 폴더의 `config.toml`, `data`, `workflows`를 새 폴더로 옮기면 돼요. 그다음부터는 앱 안에서 업데이트돼요.

## ✨ 이런 걸 해요

- **프롬프트만 쓰면 끝.** 노드 연결 없이 고정 프리셋, 캐릭터, 장면 칸으로 그림을 만들어요.
- **폰에서도.** 같은 와이파이라면 QR 한 번 찍고 비밀번호만 넣으면 폰에서 그대로 써요. 홈 화면에 추가하면 앱처럼 열려요.
- **갤러리.** 즐겨찾기, 검색, 예전에 만든 그림까지 한곳에. 그림 파일은 ComfyUI output 폴더에 그대로 있어요.
- **편집.** 이미지 불러오기 노드가 있는 워크플로를 올리면 그림을 말로 고치는 편집 모드가 생겨요.
- **게임 모드.** 게임할 때 버튼 하나로 그래픽 메모리를 비워요.
- **설치가 쉬워요.** 파이썬까지 들어 있는 zip 하나. 처음 켜면 설정 화면이 ComfyUI를 알아서 찾아요.

## 🚀 3분 만에 시작하기

1. **ComfyUI**(데스크톱 앱이나 포터블)를 설치하고 한 번 켜 둬요.
2. 아래 **Assets**에서 `ComfyRemote-1.2.1-win64.zip`을 받아 원하는 곳에 풀어요.
3. `Comfy Remote 시작.bat`을 더블클릭해요.
   "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행**을 눌러요.
4. 브라우저에 열린 설정 화면을 6단계만 따라가면 끝이에요. 바탕화면에 `Comfy Remote` 바로가기도 생겨요.

| 연결 | 워크플로 | 폰 접속 |
| :---: | :---: | :---: |
| <img src="https://github.com/Nitrine/comfy-remote/raw/v1.0.0/docs/images/setup-2-connect.png" width="260" alt="ComfyUI 자동 탐색"> | <img src="https://github.com/Nitrine/comfy-remote/raw/v1.0.0/docs/images/setup-4-workflows.png" width="260" alt="워크플로 고르기"> | <img src="https://github.com/Nitrine/comfy-remote/raw/v1.0.0/docs/images/setup-5-access.png" width="260" alt="비밀번호와 QR"> |
| 켜져 있는 ComfyUI를 찾고, 원하면 같이 켜요 | 기본 생성 견본과 체크포인트를 고르거나 내 워크플로를 올려요 | 비밀번호를 정하고 QR을 찍으면 폰에서 열려요 |

<p align="center">
  <img src="https://github.com/Nitrine/comfy-remote/raw/v1.0.0/docs/images/main-phone.png" alt="폰 화면" width="300">
</p>

## 📋 필요한 것

- Windows 10/11 64비트
- ComfyUI가 설치된 PC (NVIDIA 그래픽카드 권장)
- 폰에서 쓰려면 PC와 같은 와이파이

## 🔄 업데이트

새 버전이 나오면 화면 위쪽에 **새 버전** 배지가 보여요. 누르면 관리 탭으로 가고, **지금 업데이트**를 누르면 끝이에요.
업데이트는 Comfy Remote가 켜진 PC에서 해 주세요. `config.toml`, `data`, `workflows`는 그대로 남아요.

## ❓ 자주 묻는 것

- **그림은 어디에 저장돼요?** ComfyUI의 output 폴더예요. Comfy Remote 폴더를 지워도 그림은 안전해요.
- **끄려면?** Comfy Remote 시작 때 뜬 까만 창을 닫으면 돼요.
- **설정을 바꾸려면?** 이 PC에서 연 화면 위쪽의 **설정**을 눌러요.
- **문제가 생겼어요.** 까만 창에 나온 메시지를 캡처해서 [이슈](https://github.com/Nitrine/comfy-remote/issues)로 알려 주세요.
