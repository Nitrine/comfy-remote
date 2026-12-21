<p align="center">
  <img src="https://github.com/Nitrine/comfy-remote/raw/v1.0.0/docs/images/main-pc.png" alt="Comfy Remote 생성 화면" width="860">
</p>

<p align="center"><b>ComfyUI를 프롬프트 한 줄로.</b> PC 브라우저와 폰에서 그리고, 만든 그림은 갤러리에 모여요.</p>

## ✨ 이런 걸 해요

- **프롬프트만 쓰면 끝.** 노드 연결 없이 고정 프리셋, 캐릭터, 장면 칸으로 그림을 만들어요.
- **폰에서도.** 같은 와이파이라면 QR 한 번 찍고 비밀번호만 넣으면 폰에서 그대로 써요. 홈 화면에 추가하면 앱처럼 열려요.
- **갤러리.** 즐겨찾기, 검색, 예전에 만든 그림까지 한곳에. 그림 파일은 ComfyUI output 폴더에 그대로 있어요.
- **편집.** 이미지 불러오기 노드가 있는 워크플로를 올리면 그림을 말로 고치는 편집 모드가 생겨요.
- **게임 모드.** 게임할 때 버튼 하나로 그래픽 메모리를 비워요.
- **설치가 쉬워요.** 파이썬까지 들어 있는 zip 하나. 처음 켜면 설정 화면이 ComfyUI를 알아서 찾아요.

## 🚀 3분 만에 시작하기

1. **ComfyUI**(데스크톱 앱이나 포터블)를 설치하고 한 번 켜 둬요.
2. 아래 **Assets**에서 `ComfyRemote-1.0.0-win64.zip`을 받아 원하는 곳에 풀어요.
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

새 버전이 나오면 화면 위쪽에 **새 버전** 버튼이 보여요.
새 zip을 풀고, 예전 폴더의 `config.toml`, `data`, `workflows`를 새 폴더로 옮기면 설정과 기록이 그대로예요.

## ❓ 자주 묻는 것

- **그림은 어디에 저장돼요?** ComfyUI의 output 폴더예요. Comfy Remote 폴더를 지워도 그림은 안전해요.
- **끄려면?** Comfy Remote 시작 때 뜬 까만 창을 닫으면 돼요.
- **설정을 바꾸려면?** 이 PC에서 연 화면 위쪽의 **설정**을 눌러요.
- **문제가 생겼어요.** 까만 창에 나온 메시지를 캡처해서 [이슈](https://github.com/Nitrine/comfy-remote/issues)로 알려 주세요.
