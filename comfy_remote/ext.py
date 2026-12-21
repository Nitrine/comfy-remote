"""확장 기능 붙이는 방법

코어(생성·편집·갤러리)는 확장 기능이 무엇인지 몰라요. 확장은 `Extension` 을 상속해서
`setup()` 에서 라우터를 붙이고, `core.jobs` 의 끼어들기 자리(submit_guards, game_mode_hooks,
state_providers, hidden_sources)와 `core.state_refreshers` 에 함수를 등록해요.

    from comfy_remote.app import create_app
    from comfy_remote.config import load_config

    app = create_app(load_config(), extensions=[MyExtension()])

프론트 쪽은 `scripts`/`styles` 에 적은 파일을 생성 화면이 불러와요. 스크립트는 전역 `CR` 객체
(static/app.js 맨 아래 참고)로 버튼·칸·상태 표시를 추가해요.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .app import Core


class Extension:
    name: str = "extension"
    scripts: list[str] = []   # 생성 화면이 불러올 JS 주소 (예: "/hub/assist.js")
    styles: list[str] = []    # 생성 화면이 불러올 CSS 주소

    def setup(self, core: "Core") -> None:
        """앱을 만들 때 한 번. 라우터·정적 파일·끼어들기 함수를 여기서 붙여요 (코어 화면보다 먼저 등록돼요)"""

    async def startup(self, core: "Core") -> None:
        """서버가 뜰 때 (작업 큐가 시작된 뒤)"""

    async def shutdown(self, core: "Core") -> None:
        """서버가 내려갈 때 (작업 큐가 멈추기 전)"""
