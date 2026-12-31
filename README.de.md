# game-assets

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Français](README.fr.md) | Deutsch | [Español](README.es.md) | [Português (Brasil)](README.pt-BR.md) | [Русский](README.ru.md)

> Dies ist eine gekürzte Übersetzung der [englischen README](README.md), und die englische Fassung gilt. Die Übersetzung entstand mit Hilfe von KI. Etwas ist falsch oder klingt holprig? [Erstelle ein Issue](https://github.com/Rare-Works/game-assets/issues) oder schick gleich einen PR.

Ein MCP-Server, mit dem ein KI-Agent (Claude, Codex, Cursor und andere) kostenlose Grafiken und Sounds findet, die zu deinem Spiel passen. Er zeigt sie dir und legt sie als Platzhalter ins Projekt. Ist die endgültige Version fertig, kommt sie an denselben Pfad, und am Code ändert sich nichts. Lizenz und Quelle jeder Datei werden geprüft und festgehalten.

Standardmäßig wird nur CC0-Material verwendet. Bist du mit einer Namensnennung einverstanden, kommt auch CC-BY dazu.

**Ist Unity, Godot, Unreal oder Blender offen und unser kostenloses Add-on eingeschaltet, kann der Agent die Assets auch direkt in deine Szene setzen, verschieben und drehen, ganz ohne eigenen Engine-MCP.**

Du musst vorher nichts herunterladen und brauchst kein Konto: Das Tool sucht online und holt nur die Dateien, die du einsetzt.

Es gibt 3D-Modelle, Sprites, Tilesets, Hintergründe, Texturen, Himmel, UI, Icons, Schriften, Effekte, Animationen, Sounds, Musik und Stimmen. Zu den Quellen gehören Poly Haven, ambientCG, Quaternius, KayKit, Smithsonian, Sketchfab, öffentliche Kopien von Kenney und OpenGameArt und [viele mehr](README.md#sources). Ein Teil davon ist mit KI erstellt: Das ist gekennzeichnet, wenn die Urheber es angeben, und du kannst den Agenten bitten, solche Assets wegzulassen.

Außerdem erstellt das Tool [leichtere Kopien](README.md#optional-lower-detail-models) von schweren 3D-Modellen. Spiele mit Unity, Godot, Unreal und three.js können automatisch auf sie umschalten, wenn das Modell weit weg ist.

![Demo: Jemand bittet den Agenten, eine Stadt aus grauen Klötzen durch Low-Poly-Modelle zu ersetzen](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

Willst du sehen, was dabei herauskommt? Auf [ga.rare-works.com](https://ga.rare-works.com) findest du die Testspiele, die mit dem Tool entstanden sind, jeweils mit dem Prompt. Die meisten laufen direkt im Browser.

**[Komm auf unseren Discord-Server](https://discord.gg/wACuQ84bZr).** Zeig, woran du arbeitest, hol dir Hilfe direkt von der Person, die das Tool entwickelt, und stimm ab, was als Nächstes dazukommt.

## Installation
Du brauchst [uv](https://docs.astral.sh/uv/getting-started/installation/) und Python 3.12 oder neuer (falls es fehlt: `uv python install 3.12`).

Noch kein uv? Eine Zeile installiert es. Öffne danach ein neues Terminal.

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

Lieber npm? `npx -y @rare-works/game-assets-mcp` startet dasselbe Tool und braucht ebenfalls uv. Es ist unser einziges npm-Paket.

**Codex**, in `~/.codex/config.toml`:
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor und andere MCP-Clients:**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
Die Konfigurationsdatei von VS Code ist etwas anders aufgebaut: Nimm dafür den [Link zur Installation mit einem Klick](README.md#set-up) in der englischen README.

**Claude Desktop:** Lade [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) herunter und öffne die Datei. Mehr musst du nicht installieren.

**Add-ons für Editoren** (alle außer Unreal brauchen uv; die einzelnen Schritte stehen in der [englischen README](README.md#set-up)):

| Editor | Download |
|---|---|
| Blender 4.2 oder neuer | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 oder neuer | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 oder neuer | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

Andere Clients stehen in [docs/install.md](docs/install.md). Optional kannst du [Blender](https://www.blender.org/download/) installieren: Damit bekommst du Vorschaubilder für 3D-Modelle, die keine haben, und FBX- oder OBJ-Dateien werden in GLB umgewandelt.

## API-Schlüssel
Alle Quellen funktionieren ohne Schlüssel, außer Poly Pizza und Sketchfab. Ohne Schlüssel sind nur diese beiden Quellen aus, alles andere läuft.

Füge keinen Schlüssel in den Chat ein und schreib ihn in keine Projektdatei. Führe diese Befehle in deinem eigenen Terminal aus. Der Schlüssel landet im Passwortspeicher deines Systems:
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## Was du sagen kannst
Sag deiner KI in normalen Worten, was das Spiel braucht. Diese Prompts kannst du kopieren:

- „Such Pixel-Art für ein mittelalterliches Dorf von oben: ein Tileset mit 16-px-Kacheln, ein paar Häuser und ein paar Figuren.“
- „Such Low-Poly-3D-Modelle für ein Weltraumspiel: ein Raumschiff, ein paar Planeten und Felsen. Nichts von KI.“
- „Such realistische Texturen für Waldboden, eine Steinmauer und Baumrinde.“
- „Such Musik und Sounds für ein Fantasy-RPG: ein Stadtthema, einen Schwerthieb und Schritte.“
- „Ich weiß noch nicht, welchen Stil ich will. Bau drei verschiedene ein, zwischen denen ich im Spiel wechseln kann.“

Der Agent sucht mit englischen Stichwörtern, weil die meisten Assets englische Namen haben.

**Wie bleibt der Stil einheitlich?** Es geht nicht nur nach Stichwörtern. Das Tool merkt sich den Stil des Spiels (Pixel-Art, Low-Poly, realistisch, gemalt), die Perspektive, die Kachelgröße und Referenzbilder. Was dazu passt oder aus einem Paket stammt, das dein Spiel schon nutzt, steht weiter vorn. Die Vorschau zeigt die Kandidaten neben Bildern aus deinem Spiel, und du entscheidest.

**Das geht auch:**
- „Ich mag Neon, keine Kritzeleien und nichts von KI.“ Der Agent bietet an, sich das für alle deine Spiele zu merken. Es bleibt auf deinem Computer.
- „Mach langsamer.“ Dann zeigt er immer nur eine Auswahl und wartet auf deine Antwort. Mit „Mach schneller“ geht es normal weiter.
- „Zeig mir, was in meinem Spiel ist.“ Du siehst die eingesetzten Assets als Karten, jede mit dem Knopf „Change this“ zum Austauschen. Markiere so viele, wie du willst, und schicke sie zusammen ab. Ist ein Auftrag fertig, zeigt der Agent sie dir von selbst.
- „Was in meinem Spiel ist mit KI gemacht?“ Du bekommst eine Liste, nach den Angaben der Urheber. Das hilft, wenn ein Shop wie Steam danach fragt.
- „Nimm nie wieder Sketchfab.“ Die Quelle taucht in keiner Suche mehr auf, bis du es dir anders überlegst.
- „Such eine Figur, die laufen, angreifen und sterben kann.“ Figuren mit diesen Animationen stehen vorn.
- „Lass diese Kuh laufen.“ Steht ein unbewegtes Tier ohne Skelett auf vier getrennten Beinen, baut das Tool aus seiner Form ein Skelett. Danach kann es mit einer kostenlosen Animationsbibliothek gehen, rennen, sitzen oder schlafen. Das geht auch bei einem unbewegten Menschen, Zombie oder Kobold, wenn Beine und Arme frei vom Körper stehen.
- „Mach eine leichtere Version von diesem Baum für die Ferne.“ Neben der Datei entsteht eine Kopie mit weniger Dreiecken, das Original bleibt, wie es ist. Dafür brauchst du das kostenlose [glTF Transform](https://gltf-transform.dev/cli). Mehrere Stufen, die automatische Erstellung und die Grenzen erklärt die [englische README](README.md#optional-lower-detail-models).
- „Pack die Texturen dieses Modells in einen Atlas.“ Das Tool legt eine Kopie an, die mit weniger Draw Calls auskommen kann, aber nur, wenn es sich rechnerisch lohnt. Das geht bei GLB-Modellen ohne Animation ([mehr dazu](README.md#optional-texture-atlases)).
- „Welche Texturen brauchen am meisten Speicher?“ Du bekommst eine Schätzung, die größten zuerst, und was eine halb so große Version sparen würde ([mehr dazu](docs/texture-memory.md)). Mit „Ist meine Szene zu schwer?“ siehst du bei verbundenem Editor, wie viele Draw Calls und Dreiecke sie braucht und was sie senken könnte ([mehr dazu](docs/scene-budgets.md)).

So schaltet dein Spiel automatisch auf die leichteren Kopien um: [three.js](docs/web-lod.md), [Godot](docs/godot-lod.md), [Unity](docs/unity-lods.md), [Unreal](docs/unreal-lod.md). Hat ein three.js-Spiel viele gleiche unbewegte Objekte, etwa Zäune, zeichnet [dieses Hilfsskript](docs/web-instancing.md) sie zusammen.

## Endgültige Assets einsetzen
Ist die endgültige Version fertig, legt `asset_finalize` sie an denselben Pfad. Das Tool sagt Bescheid, wenn die Füße eines Sprites nicht mehr an derselben Stelle sind, wenn ein 3D-Modell einen anderen Ursprung, eine andere Größe oder Blickrichtung hat oder wenn ihm Animationen oder Knochen fehlen. Mit deinem Einverständnis korrigiert es Position, Ursprung und Größe in der Kopie des Spiels. Deine eigene Datei bleibt unverändert. Eine geänderte Fassung eines CC-BY-Assets behält ihre Namensnennung. Ein Name ist falsch geschrieben? Sag es einfach: Ohne `path` korrigiert das Tool nur die Nennung. War das alte Bild besser? `asset_restore` zeigt Alt und Neu nebeneinander und legt das alte wieder an seinen Platz. Es prüft auch die Form eines fertigen Modells: Zeigen Flächen nach innen, sodass man durch eine Seite hindurchsieht, oder hat es kleine Löcher, sagt es das und repariert mit deinem Ja die Kopie im Spiel.

## Ohne Agent
Assets im Browser ansehen und auswählen:
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine` kann `web`, `unity`, `godot`, `unreal`, `roblox` oder `other` sein. Willst du dich nur umsehen, lass `--project` weg.

Dateien verloren oder neuer Computer? Dieser Befehl holt anhand von `game-assets.json` dieselben Dateien wieder:
```
uvx game-assets restore --project path/to/game
```

## Lizenzen
- Standardmäßig nur CC0. Sagst du dem Agenten, dass Namensnennung in Ordnung ist, nutzt er auch CC-BY (2.0 bis 4.0) und OGA-BY 3.0.
- Alle nötigen Nennungen stehen in `ASSET_CREDITS.md`. Übernimm sie in die Credits deines Spiels.
- BY-SA, GPL, nicht kommerziell (NC) und ohne Bearbeitung (ND) werden nie verwendet, unklare Lizenzen auch nicht.
- Die Prüfung kann nur lesen, was die Urheber angegeben haben. Sieht etwas nach einer bekannten Marke oder einem bekannten Spiel aus, prüf es bitte selbst. Das hier ist keine Rechtsberatung.

## Feedback
Fragen und Ideen sind in den [GitHub-Issues](https://github.com/Rare-Works/game-assets/issues) willkommen, gern auch auf Deutsch. Der Code steht unter der [MIT-Lizenz](LICENSE).

**Du machst selbst Assets?** Es gibt zwei Wege ins Tool: Sie bleiben in deinem eigenen GitHub-Repo und das Tool liest sie dort ([Link schicken](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml)), oder dein Paket kommt mit deinem Namen in unser [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack) ([Link schicken](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml)). [Der Leitfaden für Künstler](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md) (Englisch) stellt beide nebeneinander.

## Das Projekt unterstützen
Das Tool ist kostenlos und bleibt es auch. Hat es dir Zeit gespart, kannst du uns [einen Kaffee ausgeben](https://buymeacoffee.com/rareworks). Nichts davon ist für private Zwecke: Das Geld geht in Tests und in die Dienste, die wir brauchen, um das Tool zu entwickeln und anzubieten. Ein Stern, ein gemeldeter Fehler oder ein Beitrag zum Code hilft genauso.
