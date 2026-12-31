# game-assets

[English](README.md) | 简体中文 | [日本語](README.ja.md) | [한국어](README.ko.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Español](README.es.md) | [Português (Brasil)](README.pt-BR.md) | [Русский](README.ru.md)

> 这是 [英文 README](README.md) 的简要翻译，以英文版为准。译文由 AI 辅助完成，如有错误或不通顺的地方，欢迎[提交 issue](https://github.com/Rare-Works/game-assets/issues) 或直接发 PR 改正。

这是一个 MCP 服务器，让 AI 智能体（Claude、Codex、Cursor 等）为你的游戏寻找合适的免费美术素材：先给你看预览，再作为占位素材放进项目。等正式素材做好后，放到同一个路径即可，代码不用改。每个文件的许可证和来源都会检查并记录下来。

默认只使用 CC0 素材；如果你同意署名，也可以使用 CC-BY 素材。

**在 Unity、Godot、Unreal 或 Blender 中安装我们的免费插件并打开开关后，智能体还可以把素材直接放进你打开的场景里，并移动、旋转它们，不需要另外的引擎 MCP。**

不用提前下载素材库，也不需要注册账号：它在线搜索，只下载你要用的文件。

支持 3D 模型、精灵图、瓦片地图、背景、纹理、天空、UI、图标、字体、特效、动画、音效、音乐和语音。来源包括 Poly Haven、ambientCG、Quaternius、KayKit、Smithsonian、Sketchfab、Kenney 和 OpenGameArt 的公开副本等（[完整列表](README.md#sources)）。其中有些素材是 AI 生成的：作者注明的都会标出来，你也可以让智能体排除它们。

它还可以为较重的 3D 模型生成[更轻的副本](README.md#optional-lower-detail-models)，Unity、Godot、Unreal 和 three.js 游戏能在模型离得远时自动切换过去。

![演示：用户让智能体把灰色方块小镇换成低多边形风格的模型](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

想看实际效果？[ga.rare-works.com](https://ga.rare-works.com) 上有用它做的测试游戏，可以直接在浏览器里玩，也能看到每个游戏所用的提示词。

**[加入我们的 Discord](https://discord.gg/wACuQ84bZr)**：展示你正在做的游戏，向工具作者求助，并投票决定接下来添加什么。

## 安装
需要先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Python 3.12 或更新版本（没有的话运行 `uv python install 3.12`）。

还没有 uv？一行命令即可安装，然后打开一个新终端。

Windows (PowerShell):
```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
macOS, Linux:
```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Claude Code：**
```
claude mcp add game-assets -- uvx game-assets@latest
```

习惯用 npm？`npx -y @rare-works/game-assets-mcp` 启动的是同一个工具，同样需要 uv。这是我们唯一的 npm 包。

**Codex**，写入 `~/.codex/config.toml`：
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor、VS Code 和其他 MCP 客户端：**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
VS Code 的配置文件格式略有不同，请使用英文 README 中的[一键安装链接](README.md#set-up)。

**Claude Desktop：** 下载 [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) 并打开，不需要安装其他东西。

**编辑器插件**（都需要先安装 uv，Unreal 除外；安装步骤见[英文说明](README.md#set-up)）：

| 编辑器 | 下载 |
|---|---|
| Blender 4.2 或更新 | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 或更新 | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 或更新 | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

其他客户端见 [docs/install.md](docs/install.md)。可选：安装 [Blender](https://www.blender.org/download/)，可以为没有图片的 3D 模型生成预览，并把 FBX 或 OBJ 转换成 GLB。

## API 密钥
除了 Poly Pizza 和 Sketchfab，所有来源都不需要密钥。没有密钥时只是这两个来源不可用，其他一切正常。

请不要把密钥粘贴到聊天里，也不要写进项目文件。在你自己的终端里运行下面的命令，密钥会保存到系统的密码库：
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## 可以怎么说
用平常的话告诉 AI 你的游戏需要什么。可以直接复制这些提示词：

- “帮我找一套俯视角中世纪村庄的像素素材：16px 的瓦片、几栋房子和几个角色。”
- “帮我找太空游戏用的低多边形 3D 模型：一艘飞船、几个行星和岩石。不要 AI 生成的。”
- “帮我找写实纹理：森林地面、石墙和树皮。”
- “帮我找奇幻 RPG 的音乐和音效：小镇音乐、剑击声和脚步声。”
- “我还没想好画风。先做三种不同的风格，让我在游戏里切换比较。”

智能体会把你的话转成英文关键词去搜索，因为素材的名字大多是英文。

**它怎么保持风格统一？** 不只是看关键词。工具会记录游戏的风格（像素、低多边形、写实、手绘）、视角、瓦片大小和参考图。符合这些条件的素材、以及和你已经放进游戏的素材来自同一素材包的，会排在前面。预览图会把候选素材和你游戏自己的截图放在一起比较，最后由你来决定。

**还可以这样说：**
- “我喜欢霓虹风格，不要涂鸦风格，也不要 AI 生成的素材。”智能体会问你是否要把这些喜好用在你所有的游戏里（只保存在你自己的电脑上）。
- “慢一点。”它会每次只给你看一组素材，等你决定后再继续；说“快一点”就恢复。
- “让我看看游戏里现在有哪些素材。”已放入的素材会以卡片显示，每张卡片都有“Change this”按钮，可以换成别的。想换几个就标记几个，然后一次发送。任务完成后，智能体会主动展示这些卡片。
- “我的游戏里哪些素材是用 AI 做的？”你会得到一份清单，以作者的说明为准。Steam 这类商店要求说明时用得上。
- “不要再用 Sketchfab。”这个来源以后不会再出现在搜索里，直到你改变主意。
- “找一个会走路、攻击和倒下的角色。”带有这些动作的角色会排在前面。
- “让这头牛走起来。”没有骨骼的静态四足动物模型，只要四条腿分开站立，工具就会根据它的外形生成骨骼，再配上免费动画库里的走路、奔跑、坐下、睡觉等动作。静态的人物、僵尸或哥布林模型也可以，只要双腿分开、双臂离开身体。
- “给这棵树做一个远处用的轻量版本。”会在原文件旁边生成一个面数更少的副本，原文件不变。适用于静态、带节点动画或带蒙皮的 GLB 占位模型和正式模型（每个顶点最多受四根骨骼影响），需要先安装免费的 [glTF Transform](https://gltf-transform.dev/cli)。需要多个细节层级时，可用 `ratios=[0.75, 0.5, 0.25]` 代替 `ratio`，比例按降序排列。每一级都从原模型生成，跳过无法进一步减少三角形数量的结果。生成成功后会替换整组副本。未开启自动生成时，换成正式模型后要重新生成副本。安装了 Blender 后，可以用 `compare=True` 并排查看原模型和各级轻量版本。预览只显示一个姿势，请在游戏中播放动画，检查关节和服装。
- 自动生成轻量副本默认关闭。`project_style(lod="auto")` 会在以后放入或换成正式模型时，为超过 5,000 个三角形的 GLB 尝试生成一个保留一半三角形的副本。用 `asset_place(lod=[0.75, 0.5])` 可指定比例，不限模型大小，批量放入时对所有模型生效。`lod="off"` 可关闭。换成正式模型时沿用该位置的设置，未单独设置时使用项目当前的偏好，也可以用 `asset_finalize` 的 `lod` 参数覆盖。生成失败不会影响已放入的原模型和署名。
- 游戏可以自动切换到轻量版本，走近时再切回原模型，角色动画不会中断。Three.js 网页游戏用[辅助脚本](docs/web-lod.md)，Godot 用插件面板里的[按钮](docs/godot-lod.md)，Unity 用[菜单](docs/unity-lods.md)生成标准的 LOD Group，Unreal 5.9 用需要 C++ 编译的[可选插件](docs/unreal-lod.md)。
- Three.js 网页游戏里有很多相同的静态物件（例如栅栏、书架）时，可以用[辅助脚本](docs/web-instancing.md)把它们合并绘制，减少绘制次数。
- “把这个模型的贴图按类型合成图集。”会把兼容的贴图按类型分别打包，原文件不变。只适用于没有动画的 GLB 模型（[详情](README.md#optional-texture-atlases)）。只有预计绘制次数减少或文件变小时，才会在原文件旁边生成副本。需要时还可以把共用贴图的部件合并，进一步减少绘制次数。
- “哪些贴图最占显存？”你会得到一份估算，从大到小排列，并说明长宽减半能省多少（[详情](docs/texture-memory.md)）。连接编辑器后问“我的场景是不是太重了？”，可以看到绘制次数和三角形数量，以及哪些做法可能减少它们（[详情](docs/scene-budgets.md)）。

## 换成正式素材
正式素材做好后，`asset_finalize` 会把它放到同一个路径。如果精灵图的脚的位置变了，或者 3D 模型的原点、大小、朝向、动画或骨骼和原来的不一样，它会告诉你；经你同意后，它可以把位置、原点和大小调整回来。你自己的文件不会被修改。如果正式素材是 CC-BY 素材的修改版（例如更轻量的模型），署名会保留；其他需要署名的正式素材也会写入署名列表。如果作者的名字写错了，直接告诉它：不给 `path` 时，它只更正署名，不改动素材。觉得换之前的素材更好？`asset_restore` 会把新旧素材并排显示，并把旧素材放回原处。它还会检查正式模型的形状：如果有些面朝内，从一侧能直接看穿，或者有小洞，它会告诉你；经你同意后，会修好游戏里的那份副本。

## 不用智能体
在浏览器里浏览和挑选素材：
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine` 可以是 `web`、`unity`、`godot`、`unreal`、`roblox` 或 `other`。只想看看的话，去掉 `--project` 即可。

素材文件丢失，或者换了电脑？下面的命令会根据 `game-assets.json` 重新下载同样的文件：
```
uvx game-assets restore --project path/to/game
```

## 许可证
- 默认只使用 CC0 素材。告诉智能体“可以署名”后，也会使用 CC-BY（2.0 到 4.0）和 OGA-BY 3.0 素材。
- 需要署名的内容会写进 `ASSET_CREDITS.md`，请放到游戏的制作人员名单里。
- 相同方式共享（BY-SA）、GPL、非商业（NC）和禁止演绎（ND）的素材一律不用，不清楚的也不用。
- 许可证检查只能读到作者写下的内容。看起来像知名品牌或游戏的素材，请自己再确认一下。以上不是法律意见。

## 反馈
欢迎在 [GitHub issue](https://github.com/Rare-Works/game-assets/issues) 里提问题和建议，用中文写也可以。本项目的代码采用 [MIT 许可证](LICENSE)。

**你自己做素材？** 有两种方式让它进入本工具：素材留在你自己的 GitHub 仓库，由工具从那里读取（[发送链接](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml)）；或者把你的素材包署上你的名字，放进我们的 [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack)（[发送链接](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml)）。[给创作者的指南](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md)（英文）把两种方式放在一起比较。

## 支持本项目
本工具免费，以后也免费。如果它帮您省了时间，可以[请我们喝杯咖啡](https://buymeacoffee.com/rareworks)。打赏不会用于个人收益，只用于测试，以及开发和提供本工具所需的服务。点一颗星、报告问题或提交代码，同样是很大的帮助。
