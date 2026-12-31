# game-assets

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | Français | [Deutsch](README.de.md) | [Español](README.es.md) | [Português (Brasil)](README.pt-BR.md) | [Русский](README.ru.md)

> Ceci est une traduction abrégée du [README anglais](README.md), qui fait foi. Elle a été réalisée avec l'aide d'une IA. Une erreur ou une phrase maladroite ? [Ouvrez une issue](https://github.com/Rare-Works/game-assets/issues) ou envoyez directement une PR.

Un serveur MCP qui permet à un agent IA (Claude, Codex, Cursor et d'autres) de trouver des ressources graphiques et sonores gratuites adaptées à votre jeu, de vous les montrer, puis de les placer dans le projet comme éléments provisoires. Quand la version finale est prête, elle prend place au même chemin : aucun code à modifier. La licence et la source de chaque fichier sont vérifiées et notées.

Par défaut, seules les ressources CC0 sont utilisées. Si vous acceptez de créditer les auteurs, les ressources CC-BY le sont aussi.

**Avec Unity, Godot, Unreal ou Blender ouvert et notre extension gratuite activée, l'agent peut aussi placer les ressources directement dans votre scène, les déplacer et les tourner, sans autre MCP dédié au moteur.**

Rien à télécharger à l'avance et aucun compte à créer : l'outil cherche en ligne et ne récupère que les fichiers que vous placez.

Il couvre les modèles 3D, sprites, tilesets, décors, textures, ciels, interfaces, icônes, polices, effets, animations, sons, musiques et voix. Les sources comprennent Poly Haven, ambientCG, Quaternius, KayKit, Smithsonian, Sketchfab, des copies publiques de Kenney et d'OpenGameArt, et [bien d'autres](README.md#sources). Une partie des ressources est générée par IA : elles sont signalées quand l'auteur l'indique, et vous pouvez demander à l'agent de les écarter.

Il peut aussi créer des [copies plus légères](README.md#optional-lower-detail-models) des modèles 3D lourds. Les jeux Unity, Godot, Unreal et three.js peuvent passer à ces copies automatiquement quand le modèle est loin.

![Démonstration : l'utilisateur demande à l'agent de remplacer une ville de blocs gris par des modèles low-poly](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

Envie de voir le résultat ? Sur [ga.rare-works.com](https://ga.rare-works.com), vous trouverez les jeux de test créés avec l'outil, avec le prompt de chacun. La plupart se jouent dans le navigateur.

**[Rejoignez-nous sur Discord](https://discord.gg/wACuQ84bZr).** Montrez ce que vous créez, demandez de l'aide à la personne qui développe l'outil et votez pour les prochains ajouts.

## Installation
Il faut [uv](https://docs.astral.sh/uv/getting-started/installation/) et Python 3.12 ou plus récent (sinon, lancez `uv python install 3.12`).

Pas encore uv ? Une ligne suffit pour l'installer. Ouvrez ensuite un nouveau terminal.

Windows (PowerShell):
```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
macOS, Linux:
```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Claude Code :**
```
claude mcp add game-assets -- uvx game-assets@latest
```

Vous préférez npm ? `npx -y @rare-works/game-assets-mcp` lance le même outil et a aussi besoin d'uv. C'est notre seul paquet npm.

**Codex**, dans `~/.codex/config.toml` :
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor et autres clients MCP :**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
Le fichier de configuration de VS Code a un format un peu différent : utilisez le [lien d'installation en un clic](README.md#set-up) du README anglais.

**Claude Desktop :** téléchargez [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) et ouvrez-le. Rien d'autre à installer.

**Extensions pour éditeurs** (uv est requis, sauf pour Unreal ; les étapes sont dans le [README anglais](README.md#set-up)) :

| Éditeur | Téléchargement |
|---|---|
| Blender 4.2 ou plus récent | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 ou plus récent | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 ou plus récent | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

Pour les autres clients, voir [docs/install.md](docs/install.md). En option, installez [Blender](https://www.blender.org/download/) pour obtenir un aperçu des modèles 3D qui n'ont pas d'image et convertir les fichiers FBX ou OBJ en GLB.

## Clés d'API
Toutes les sources fonctionnent sans clé, sauf Poly Pizza et Sketchfab. Sans clé, seules ces deux sources sont désactivées ; tout le reste fonctionne.

Ne collez pas de clé dans la discussion et n'en mettez pas dans un fichier du projet. Lancez ces commandes dans votre propre terminal : la clé est enregistrée dans le gestionnaire de mots de passe du système.
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## Que demander ?
Dites simplement à votre IA ce qu'il faut au jeu. Vous pouvez copier ces prompts :

- « Trouve du pixel art pour un village médiéval vu de dessus : un tileset de 16 px, quelques maisons et quelques personnages. »
- « Trouve des modèles 3D low-poly pour un jeu spatial : un vaisseau, quelques planètes et des rochers. Rien de généré par IA. »
- « Trouve des textures réalistes : sol de forêt, mur de pierre et écorce d'arbre. »
- « Trouve de la musique et des sons pour un RPG fantasy : un thème de village, un coup d'épée et des bruits de pas. »
- « Je ne sais pas encore quel style je veux. Prépares-en trois différents pour que je puisse passer de l'un à l'autre dans le jeu. »

L'agent traduit votre demande en mots-clés anglais, car la plupart des ressources portent un nom anglais.

**Comment le style reste-t-il cohérent ?** L'outil ne se fie pas qu'aux mots-clés. Il retient le style du jeu (pixel art, low-poly, réaliste, peint), la vue, la taille des tuiles et des images de référence. Les ressources qui y correspondent, et celles des packs déjà utilisés dans le jeu, passent en premier. L'aperçu montre les candidats à côté des captures d'écran de votre jeu, et c'est vous qui décidez.

**Vous pouvez aussi dire :**
- « J'aime le néon, pas les gribouillis, et rien de généré par IA. » L'agent propose de retenir ces goûts pour tous vos jeux. Ils restent sur votre ordinateur.
- « Ralentis. » Il montre alors une seule série à la fois et attend votre décision. « Accélère » revient au rythme normal.
- « Montre-moi ce qu'il y a dans mon jeu. » Vous voyez les assets en place sous forme de cartes, chacune avec un bouton « Change this » pour en choisir un autre. Marquez-en autant que vous voulez et envoyez-les ensemble. À la fin d'un travail, l'agent les montre de lui-même.
- « Qu'est-ce qui a été fait avec l'IA dans mon jeu ? » Vous recevez une liste, d'après ce qu'indiquent les auteurs. Utile quand une boutique comme Steam le demande.
- « N'utilise plus jamais Sketchfab. » Cette source disparaît des recherches jusqu'à ce que vous changiez d'avis.
- « Trouve un personnage qui sait marcher, attaquer et mourir. » Ceux qui ont ces animations passent en premier.
- « Fais marcher cette vache. » Si un animal immobile et sans squelette se tient sur quatre pattes bien séparées, l'outil lui crée un squelette d'après sa forme. Il peut ensuite marcher, courir, s'asseoir ou dormir grâce à une bibliothèque d'animations gratuite. Cela marche aussi pour une personne, un zombie ou un gobelin immobiles, si leurs jambes sont séparées et leurs bras écartés du corps.
- « Fais une version légère de cet arbre pour quand il est loin. » Une copie avec moins de triangles est créée à côté du fichier, et l'original ne change pas. Il faut l'outil gratuit [glTF Transform](https://gltf-transform.dev/cli). Plusieurs niveaux, la création automatique et les limites sont décrits dans le [README anglais](README.md#optional-lower-detail-models).
- « Regroupe les textures de ce modèle dans un atlas. » L'outil en fait une copie qui peut demander moins d'appels de rendu, seulement si le calcul montre un gain. Cela concerne les modèles GLB sans animation ([détails](README.md#optional-texture-atlases)).
- « Quelles textures prennent le plus de mémoire ? » Vous recevez une estimation, les plus lourdes d'abord, et ce que ferait gagner une taille réduite de moitié ([détails](docs/texture-memory.md)). Avec « Ma scène est-elle trop lourde ? » et l'éditeur connecté, vous voyez combien d'appels de rendu et de triangles elle demande, et ce qui pourrait les réduire ([détails](docs/scene-budgets.md)).

Pour passer automatiquement aux copies légères : [three.js](docs/web-lod.md), [Godot](docs/godot-lod.md), [Unity](docs/unity-lods.md), [Unreal](docs/unreal-lod.md). Si un jeu three.js contient beaucoup d'objets fixes identiques, comme des clôtures, [cet assistant](docs/web-instancing.md) les dessine ensemble.

## Passer aux ressources finales
Quand la version finale est prête, `asset_finalize` la met au même chemin. L'outil vous prévient si les pieds d'un sprite ne sont plus au même endroit, ou si un modèle 3D a un autre point d'origine, une autre taille ou orientation, ou s'il lui manque des animations ou des os. Avec votre accord, il corrige la position, l'origine et la taille dans la copie du jeu. Votre propre fichier n'est jamais modifié. La version modifiée d'une ressource CC-BY garde son crédit. Le nom d'un auteur est mal écrit ? Dites-le : sans `path`, l'outil corrige seulement le crédit. L'ancienne version était mieux ? `asset_restore` montre l'ancienne et la nouvelle côte à côte et remet l'ancienne à sa place. Il vérifie aussi la forme d'un modèle final : si des faces sont tournées vers l'intérieur, si bien qu'on voit à travers un côté, ou s'il y a de petits trous, il le dit et, avec votre accord, répare la copie du jeu.

## Sans agent
Pour parcourir et choisir des ressources dans le navigateur :
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine` accepte `web`, `unity`, `godot`, `unreal`, `roblox` ou `other`. Pour simplement regarder, enlevez `--project`.

Des fichiers perdus, ou un nouvel ordinateur ? Cette commande récupère les mêmes fichiers à partir de `game-assets.json` :
```
uvx game-assets restore --project path/to/game
```

## Licences
- Par défaut, seules les ressources CC0 sont utilisées. Si vous dites à l'agent que les crédits ne posent pas de problème, il utilise aussi les ressources CC-BY (2.0 à 4.0) et OGA-BY 3.0.
- Les crédits à afficher sont écrits dans `ASSET_CREDITS.md`. Reprenez-les dans l'écran des crédits de votre jeu.
- Les licences BY-SA, GPL, non commerciales (NC) et sans modification (ND) sont toujours refusées, tout comme celles qui ne sont pas claires.
- La vérification ne peut lire que ce que l'auteur a écrit. Si une ressource ressemble à une marque ou à un jeu connu, vérifiez vous-même. Ceci n'est pas un avis juridique.

## Vos retours
Questions et idées sont les bienvenues dans les [issues GitHub](https://github.com/Rare-Works/game-assets/issues), en français aussi. Le code est sous [licence MIT](LICENSE).

**Vous créez des ressources ?** Il y a deux façons de les faire entrer dans l'outil : elles restent dans votre dépôt GitHub et l'outil les y lit ([envoyez le lien](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml)), ou votre pack rejoint, à votre nom, notre [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack) ([envoyez le lien](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml)). [Le guide pour les artistes](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md) (en anglais) compare les deux.

## Soutenir le projet
L'outil est gratuit et le restera. S'il vous a fait gagner du temps, vous pouvez [nous offrir un café](https://buymeacoffee.com/rareworks). Les dons ne servent jamais à un usage personnel : ils paient les tests et les services nécessaires pour développer et proposer l'outil. Une étoile, un bug signalé ou une contribution au code aident tout autant.
