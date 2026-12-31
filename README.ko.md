# game-assets

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | 한국어 | [Français](README.fr.md) | [Deutsch](README.de.md) | [Español](README.es.md) | [Português (Brasil)](README.pt-BR.md) | [Русский](README.ru.md)

> 이 문서는 [영어 README](README.md)를 줄여서 옮긴 번역이며, 영어판이 기준입니다. 번역에는 AI의 도움을 받았습니다. 틀리거나 어색한 부분이 있으면 [이슈](https://github.com/Rare-Works/game-assets/issues)나 PR로 알려 주세요.

AI 에이전트(Claude, Codex, Cursor 등)가 게임에 어울리는 무료 에셋을 찾도록 해 주는 MCP 서버입니다. 찾은 에셋을 먼저 보여 주고, 임시 에셋으로 프로젝트에 넣습니다. 최종 에셋이 준비되면 같은 경로에 들어가므로 코드를 바꿀 필요가 없습니다. 모든 파일의 라이선스와 출처를 확인하고 기록합니다.

기본값으로는 CC0 에셋만 사용합니다. 제작자 표시에 동의하면 CC-BY 에셋도 사용합니다.

**Unity, Godot, Unreal 또는 Blender를 열고 무료 애드온을 켜면, 에이전트가 열려 있는 씬에 에셋을 바로 배치하고 옮기고 회전할 수 있습니다. 엔진 전용 MCP는 따로 필요 없습니다.**

미리 내려받을 것도, 만들 계정도 없습니다. 온라인에서 검색하고 실제로 넣는 파일만 가져옵니다.

3D 모델, 스프라이트, 타일셋, 배경, 텍스처, 하늘, UI, 아이콘, 글꼴, 이펙트, 애니메이션, 효과음, 음악, 음성을 다룹니다. 출처는 Poly Haven, ambientCG, Quaternius, KayKit, Smithsonian, Sketchfab, Kenney와 OpenGameArt의 공개 사본, 그리고 [그 밖의 여러 곳](README.md#sources)입니다. 일부는 AI로 만든 에셋입니다. 제작자가 밝힌 경우 표시되며, 에이전트에게 빼 달라고 할 수 있습니다.

무거운 3D 모델의 [가벼운 사본](README.md#optional-lower-detail-models)도 만들 수 있습니다. Unity, Godot, Unreal, three.js 게임은 모델이 멀리 있을 때 자동으로 가벼운 사본으로 바꿀 수 있습니다.

![데모: 회색 상자로 된 마을을 로우폴리 모델로 바꿔 달라고 에이전트에게 요청하는 모습](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

결과가 궁금하다면 [ga.rare-works.com](https://ga.rare-works.com)을 보세요. 이 도구로 만든 테스트 게임과 각 게임에 쓴 프롬프트가 있습니다. 대부분 브라우저에서 바로 플레이할 수 있습니다.

**[Discord에 참여하세요](https://discord.gg/wACuQ84bZr).** 만들고 있는 게임을 보여주고, 도구를 만든 사람에게 도움을 받고, 다음에 추가할 것을 투표로 정할 수 있습니다.

## 설치
[uv](https://docs.astral.sh/uv/getting-started/installation/)와 Python 3.12 이상이 필요합니다(없으면 `uv python install 3.12`를 실행하세요).

uv가 아직 없다면 한 줄로 설치할 수 있습니다. 설치한 뒤 새 터미널을 여세요.

Windows (PowerShell):
```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
macOS, Linux:
```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Claude Code:**
```
claude mcp add game-assets -- uvx game-assets@latest
```

npm을 쓴다면 `npx -y @rare-works/game-assets-mcp`로 같은 도구를 시작할 수 있습니다. 이때도 uv가 필요합니다. 공식 npm 패키지는 이것 하나뿐입니다.

**Codex**는 `~/.codex/config.toml`에 추가합니다:
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor 및 다른 MCP 클라이언트:**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
VS Code는 설정 파일 형식이 조금 다릅니다. 영어 README의 [원클릭 설치 링크](README.md#set-up)를 사용하세요.

**Claude Desktop:** [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb)를 내려받아 여세요. 다른 것은 설치하지 않아도 됩니다.

**에디터 애드온**(Unreal을 제외하고 uv가 필요합니다. 설치 순서는 [영어 README](README.md#set-up)에 있습니다):

| 에디터 | 다운로드 |
|---|---|
| Blender 4.2 이상 | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 이상 | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 이상 | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

다른 클라이언트는 [docs/install.md](docs/install.md)를 참고하세요. 선택 사항으로 [Blender](https://www.blender.org/download/)를 설치하면 이미지가 없는 3D 모델의 미리보기를 만들고 FBX나 OBJ를 GLB로 변환할 수 있습니다.

## API 키
Poly Pizza와 Sketchfab을 제외한 모든 출처는 키 없이 작동합니다. 키가 없으면 이 두 곳만 꺼지고 나머지는 그대로 쓸 수 있습니다.

키를 채팅에 붙여 넣거나 프로젝트 파일에 적지 마세요. 직접 터미널에서 아래 명령을 실행하면 시스템의 암호 저장소에 저장됩니다.
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## 이렇게 요청하세요
게임에 필요한 것을 평소 말투로 AI에게 말하면 됩니다. 아래 프롬프트를 그대로 복사해도 됩니다.

- "탑다운 중세 마을에 쓸 픽셀 아트를 찾아 줘. 16px 타일셋이랑 집 몇 채, 캐릭터 몇 명."
- "우주 게임에 쓸 로우폴리 3D 모델을 찾아 줘. 우주선 하나, 행성 몇 개, 바위. AI로 만든 건 빼고."
- "사실적인 텍스처를 찾아 줘. 숲 바닥, 돌담, 나무껍질."
- "판타지 RPG용 음악과 효과음을 찾아 줘. 마을 음악, 칼로 베는 소리, 발소리."
- "아직 어떤 스타일로 할지 모르겠어. 서로 다른 스타일 세 가지를 만들어서 게임 안에서 바꿔 볼 수 있게 해 줘."

에셋 이름은 대부분 영어라서, 에이전트가 영어 키워드로 바꿔 검색합니다.

**스타일은 어떻게 맞추나요?** 키워드만 보지 않습니다. 게임의 스타일(픽셀 아트, 로우폴리, 사실적, 손그림), 시점, 타일 크기, 참고 이미지를 기억합니다. 여기에 맞는 에셋과 이미 게임에 쓴 팩의 에셋이 먼저 나옵니다. 미리보기는 후보를 게임 스크린샷과 나란히 보여 주며, 결정은 직접 하시면 됩니다.

**이런 말도 알아듣습니다:**
- "네온이 좋아. 낙서 같은 건 싫고, AI로 만든 것도 빼 줘." 에이전트가 이 취향을 모든 게임에 기억해 둘지 물어봅니다. 정보는 내 컴퓨터에만 저장됩니다.
- "천천히 해." 한 번에 한 묶음만 보여 주고 답을 기다립니다. "빨리 해"라고 하면 원래대로 돌아갑니다.
- "지금 내 게임에 들어 있는 에셋을 보여 줘." 배치된 에셋이 카드로 표시되고, 각 카드의 "Change this" 버튼으로 바꿀 수 있습니다. 원하는 만큼 표시해서 한 번에 보내면 됩니다. 작업이 끝나면 에이전트가 알아서 보여 줍니다.
- "내 게임에서 AI로 만든 에셋은 뭐야?" 제작자가 밝힌 내용을 바탕으로 목록을 보여 줍니다. Steam 같은 스토어에서 물어볼 때 유용합니다.
- "Sketchfab은 다시 쓰지 마." 마음이 바뀔 때까지 검색에 나오지 않습니다.
- "걷고, 공격하고, 쓰러지는 캐릭터를 찾아 줘." 그런 동작이 있는 캐릭터가 먼저 나옵니다.
- "이 소를 걷게 해 줘." 스켈레톤이 없는 정지된 동물 모델도 네 다리가 서로 떨어져 서 있으면 모양에 맞춰 스켈레톤을 만듭니다. 그러면 무료 애니메이션 모음으로 걷고, 뛰고, 앉고, 잘 수 있습니다. 사람, 좀비, 고블린의 정지된 모델도 두 다리가 떨어져 있고 두 팔이 몸에서 떨어져 있으면 똑같이 할 수 있습니다.
- "이 나무를 멀리서 보일 때 쓸 가벼운 버전으로 만들어 줘." 원본 옆에 삼각형 수가 적은 사본을 만들며 원본은 그대로입니다. 무료 [glTF Transform](https://gltf-transform.dev/cli)이 필요합니다. 여러 단계, 자동 생성, 제한은 [영어 README](README.md#optional-lower-detail-models)에 있습니다.
- "이 모델의 텍스처를 아틀라스로 묶어 줘." 드로 콜을 줄일 수 있는 사본을 만들되, 계산상 이득이 있을 때만 만듭니다. 애니메이션이 없는 GLB 모델에 해당합니다([자세히](README.md#optional-texture-atlases)).
- "메모리를 가장 많이 쓰는 텍스처는 뭐야?" 큰 것부터 추정치를 보여 주고, 가로세로를 절반으로 줄이면 얼마나 아낄 수 있는지 알려 줍니다([자세히](docs/texture-memory.md)). 에디터를 연결하고 "내 씬이 너무 무거워?"라고 물으면 드로 콜과 삼각형 수, 줄일 만한 방법을 보여 줍니다([자세히](docs/scene-budgets.md)).

가벼운 사본으로 자동 전환하기: [three.js](docs/web-lod.md), [Godot](docs/godot-lod.md), [Unity](docs/unity-lods.md), [Unreal](docs/unreal-lod.md). three.js 게임에 울타리처럼 똑같은 고정 물체가 많다면 [도우미 스크립트](docs/web-instancing.md)로 한꺼번에 그릴 수 있습니다.

## 최종 에셋으로 바꾸기
최종 에셋이 준비되면 `asset_finalize`가 같은 경로에 넣습니다. 스프라이트의 발 위치가 달라졌거나, 3D 모델의 원점, 크기, 방향이 다르거나, 애니메이션이나 본이 빠져 있으면 알려 줍니다. 동의하면 게임에 들어간 사본의 위치, 원점, 크기를 바로잡습니다. 여러분의 원본 파일은 바뀌지 않습니다. CC-BY 에셋을 수정한 버전에는 제작자 표시가 그대로 남습니다. 제작자 이름이 틀렸다면 말해 주세요. `path` 없이 실행하면 표시만 고칩니다. 이전 에셋이 더 나았다면 `asset_restore`가 이전 것과 새것을 나란히 보여 주고, 이전 것을 제자리에 되돌려 놓습니다. 최종 모델의 모양도 살펴봅니다. 면이 안쪽을 향해 한쪽이 뚫려 보이거나 작은 구멍이 있으면 알려 주고, 동의하면 게임에 있는 복사본을 고칩니다.

## 에이전트 없이 쓰기
브라우저에서 에셋을 둘러보고 고르기:
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine`에는 `web`, `unity`, `godot`, `unreal`, `roblox`, `other`를 쓸 수 있습니다. 구경만 하려면 `--project`를 빼세요.

파일이 없어졌거나 컴퓨터를 바꿨나요? 아래 명령은 `game-assets.json`을 보고 같은 파일을 다시 가져옵니다:
```
uvx game-assets restore --project path/to/game
```

## 라이선스
- 기본값은 CC0뿐입니다. 제작자 표시를 해도 된다고 말하면 CC-BY(2.0~4.0)와 OGA-BY 3.0 에셋도 사용합니다.
- 표시해야 할 내용은 `ASSET_CREDITS.md`에 기록됩니다. 게임의 크레딧 화면에 넣어 주세요.
- BY-SA, GPL, 비영리(NC), 변경 금지(ND) 에셋은 절대 쓰지 않으며, 라이선스가 불분명한 것도 쓰지 않습니다.
- 확인할 수 있는 것은 제작자가 적어 둔 내용뿐입니다. 유명 브랜드나 게임과 비슷해 보이는 에셋은 직접 한 번 더 확인하세요. 이 내용은 법률 자문이 아닙니다.

## 의견 보내기
질문과 아이디어는 [GitHub 이슈](https://github.com/Rare-Works/game-assets/issues)에 남겨 주세요. 한국어로 쓰셔도 됩니다. 코드는 [MIT 라이선스](LICENSE)입니다.

**직접 에셋을 만드시나요?** 도구에 넣는 방법은 두 가지입니다. 본인의 GitHub 저장소에 그대로 두고 도구가 거기서 읽는 방법([링크 보내기](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml))과, 제작자 이름을 달아 [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack)에 넣는 방법([링크 보내기](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml))입니다. [아티스트용 안내서](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md)(영어)에서 두 방법을 비교할 수 있습니다.

## 프로젝트 후원
이 도구는 무료이고 앞으로도 무료입니다. 시간을 아끼셨다면 [커피 한 잔](https://buymeacoffee.com/rareworks)을 사 주셔도 좋습니다. 후원금은 개인적인 이익을 위해 쓰지 않고, 테스트와 도구를 개발하고 제공하는 데 필요한 서비스에만 씁니다. 스타, 버그 제보, 코드 기여도 똑같이 큰 도움이 됩니다.
