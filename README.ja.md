# game-assets

[English](README.md) | [简体中文](README.zh-CN.md) | 日本語 | [한국어](README.ko.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Español](README.es.md) | [Português (Brasil)](README.pt-BR.md) | [Русский](README.ru.md)

> これは[英語版 README](README.md) の要約版の翻訳です。内容は英語版が優先されます。翻訳には AI を使っています。間違いや不自然な表現があれば、[issue](https://github.com/Rare-Works/game-assets/issues) か PR で教えてください。

AI エージェント（Claude、Codex、Cursor など）が、あなたのゲームに合う無料素材を探せるようにする MCP サーバーです。見つけた素材をプレビューで見せ、仮素材としてプロジェクトに配置します。正式な素材ができたら同じパスに置き換えるだけなので、コードの変更は要りません。すべてのファイルのライセンスと入手元を確認し、記録します。

初期設定で使うのは CC0 の素材だけです。クレジット表記に同意すれば、CC-BY の素材も使えます。

**Unity、Godot、Unreal、Blender を開いて無料アドオンを有効にすると、エージェントが開いているシーンに素材を直接配置し、移動や回転もできます。エンジン専用の MCP を別に用意する必要はありません。**

事前に素材をダウンロードする必要も、アカウントも不要です。オンラインで検索し、配置するファイルだけを取得します。

3D モデル、スプライト、タイルセット、背景、テクスチャ、空、UI、アイコン、フォント、エフェクト、アニメーション、効果音、音楽、ボイスに対応しています。入手元は Poly Haven、ambientCG、Quaternius、KayKit、Smithsonian、Sketchfab、Kenney と OpenGameArt の公開コピー、[その他多数](README.md#sources)です。一部は AI で作られた素材です。作者が明記しているものには印が付き、除外するようエージェントに頼むこともできます。

重い 3D モデルの[軽量コピー](README.md#optional-lower-detail-models)も作れます。Unity、Godot、Unreal、three.js のゲームでは、モデルが遠くにあるときに自動で切り替えられます。

![デモ：灰色の箱でできた町を、ローポリのモデルに置き換えるようエージェントに頼んでいる様子](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

実際の結果は [ga.rare-works.com](https://ga.rare-works.com) で見られます。このツールで作ったテスト用ゲームが、使ったプロンプトと一緒に並んでいます。ほとんどはブラウザーで遊べます。

**[Discord に参加](https://discord.gg/wACuQ84bZr)**：作っているゲームを見せたり、ツールの作者に質問したり、次に追加するものに投票したりできます。

## インストール
[uv](https://docs.astral.sh/uv/getting-started/installation/) と Python 3.12 以降が必要です（ない場合は `uv python install 3.12` を実行してください）。

uv がまだない場合は、次の1行でインストールできます。その後、新しいターミナルを開いてください。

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

npm を使う場合は、`npx -y @rare-works/game-assets-mcp` で同じツールが起動します。こちらも uv が必要です。公式の npm パッケージはこれだけです。

**Codex** は `~/.codex/config.toml` に書きます：
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor などの MCP クライアント：**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
VS Code は設定ファイルの形式が少し違います。英語版 README の[ワンクリックインストール用リンク](README.md#set-up)を使ってください。

**Claude Desktop：** [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) をダウンロードして開きます。ほかに必要なものはありません。

**エディター用アドオン**（Unreal 以外は uv が必要です。手順は[英語版 README](README.md#set-up) にあります）：

| エディター | ダウンロード |
|---|---|
| Blender 4.2 以降 | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 以降 | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 以降 | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

その他のクライアントは [docs/install.md](docs/install.md) を見てください。任意で [Blender](https://www.blender.org/download/) を入れると、画像のない 3D モデルのプレビューを作ったり、FBX や OBJ を GLB に変換したりできます。

## API キー
Poly Pizza と Sketchfab 以外は、キーなしで使えます。キーがなくても、この 2 つが使えないだけで、ほかはすべて動きます。

キーをチャットに貼り付けたり、プロジェクトのファイルに書いたりしないでください。自分のターミナルで次のコマンドを実行すると、OS のパスワード保管庫に保存されます。
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## 頼み方の例
ゲームに必要なものを、普段の言葉で AI に伝えてください。次のプロンプトはそのままコピーして使えます。

- 「見下ろし型の中世の村に使うドット絵を探して。16px のタイルセットと、家をいくつか、キャラクターを何人か。」
- 「宇宙ゲーム用のローポリ 3D モデルを探して。宇宙船と、惑星をいくつか、岩も。AI で作られたものはなしで。」
- 「リアルなテクスチャを探して。森の地面、石の壁、木の皮。」
- 「ファンタジー RPG 用の音楽と効果音を探して。町の曲、剣で斬る音、足音。」
- 「まだ画風を決めていない。違う雰囲気のものを 3 つ用意して、ゲーム内で切り替えられるようにして。」

素材の名前はほとんどが英語なので、エージェントは英語のキーワードに直して検索します。

**画風はどうやって揃えるの？** キーワードだけで選んでいるわけではありません。ゲームの画風（ドット絵、ローポリ、リアル、手描き）、視点、タイルのサイズ、参考画像を記録しています。それに合う素材や、すでにゲームで使っているパックの素材が上に出ます。プレビューでは候補をゲームのスクリーンショットと並べて見せ、最後に決めるのはあなたです。

**こんな頼み方もできます：**
- 「ネオンが好き。落書き風は苦手。AI で作られたものはなし。」この好みをすべてのゲームで覚えておくか、エージェントが確認します。情報はあなたのパソコンにだけ保存されます。
- 「もっとゆっくり。」一度に 1 組ずつ見せて、返事を待つようになります。「速くして」で元に戻ります。
- 「今ゲームに入っている素材を見せて。」配置済みの素材がカードで表示され、それぞれの「Change this」ボタンで差し替えられます。いくつでも選んで、まとめて送れます。作業が終わると、エージェントが自分から表示します。
- 「このゲームの素材で AI で作られたものはどれ？」作者の表記をもとにした一覧が出ます。Steam などのストアで申告を求められたときに役立ちます。
- 「Sketchfab はもう使わないで。」気が変わるまで、検索に出てこなくなります。
- 「歩く、攻撃する、倒れる動きのあるキャラクターを探して。」その動きを持つものが先に出ます。
- 「この牛を歩かせて。」スケルトンのない静止した動物モデルでも、4 本の脚が離れて立っていれば、形に合わせてスケルトンを作ります。無料のアニメーション集を使って、歩く、走る、座る、眠るといった動きができます。人やゾンビ、ゴブリンの静止モデルでも、両脚が離れ、両腕が体から離れていれば同じようにできます。
- 「この木の遠景用の軽いバージョンを作って。」元のファイルの隣に、三角形の少ないコピーを作ります。元のファイルは変わりません。無料の [glTF Transform](https://gltf-transform.dev/cli) が必要です。複数の段階、自動作成、制限については[英語版 README](README.md#optional-lower-detail-models) にあります。
- 「このモデルのテクスチャをアトラスにまとめて。」描画回数を減らせる可能性のあるコピーを、計算上の効果があるときだけ作ります。アニメーションのない GLB モデルが対象です（[詳細](README.md#optional-texture-atlases)）。
- 「メモリを一番使っているテクスチャはどれ？」大きい順の見積もりと、縦横を半分にしたときに減る量が出ます（[詳細](docs/texture-memory.md)）。エディターを接続して「このシーンは重すぎる？」と聞くと、描画回数と三角形の数、減らせそうな方法がわかります（[詳細](docs/scene-budgets.md)）。

軽量コピーへの自動切り替え：[three.js](docs/web-lod.md)、[Godot](docs/godot-lod.md)、[Unity](docs/unity-lods.md)、[Unreal](docs/unreal-lod.md)。three.js のゲームに柵のような同じ静止物がたくさんあるときは、[補助スクリプト](docs/web-instancing.md)でまとめて描画できます。

## 正式な素材に置き換える
正式な素材ができたら、`asset_finalize` が同じパスに置きます。スプライトの足の位置がずれたとき、3D モデルの原点、サイズ、向きが違うとき、アニメーションやボーンが足りないときは知らせます。同意すれば、ゲーム側のコピーの位置、原点、サイズを直します。あなたの元のファイルは変更しません。CC-BY 素材を改変したものは、クレジットがそのまま残ります。作者名が間違っていたら、そう伝えてください。`path` を付けなければ、クレジットだけを直します。前の素材のほうがよかったときは、`asset_restore` が新旧を並べて見せ、前の素材を元の場所に戻します。完成したモデルの形も調べます。面が内側を向いていて片側が透けて見える場合や、小さな穴がある場合は知らせ、了承を得てからゲーム内のコピーを直します。

## エージェントなしで使う
ブラウザーで素材を見て選ぶ：
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine` には `web`、`unity`、`godot`、`unreal`、`roblox`、`other` を指定できます。見るだけなら `--project` は省いてください。

ファイルをなくしたとき、パソコンを替えたときは、次のコマンドで `game-assets.json` をもとに同じファイルを取得し直せます：
```
uvx game-assets restore --project path/to/game
```

## ライセンス
- 初期設定では CC0 だけを使います。「クレジット表記をしてもいい」と伝えると、CC-BY（2.0 から 4.0）と OGA-BY 3.0 の素材も使います。
- 必要なクレジットは `ASSET_CREDITS.md` に書き出されます。ゲームのクレジット画面に載せてください。
- BY-SA、GPL、非営利（NC）、改変禁止（ND）の素材は使いません。ライセンスがはっきりしないものも使いません。
- 確認できるのは、作者が書いた内容だけです。有名なブランドやゲームに似ている素材は、自分でも確かめてください。これは法的な助言ではありません。

## フィードバック
質問やアイデアは [GitHub の issue](https://github.com/Rare-Works/game-assets/issues) へどうぞ。日本語でもかまいません。コードは [MIT ライセンス](LICENSE)です。

**素材を作っている方へ。** ツールに載せる方法は 2 つあります。自分の GitHub リポジトリに置いたまま、ツールがそこから読む方法（[リンクを送る](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml)）と、あなたの名前を付けて [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack) に入れる方法（[リンクを送る](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml)）です。[アーティスト向けガイド](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md)（英語）で 2 つを比べられます。

## プロジェクトを支援する
このツールは無料で、これからも無料です。時間の節約になったら、[コーヒーをおごって](https://buymeacoffee.com/rareworks)もらえるとうれしいです。いただいたお金を個人的な利益に使うことはなく、テストと、ツールの開発と提供に必要なサービスに充てます。スター、バグの報告、コードの提供も同じくらい助かります。
