# game-assets

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Español](README.es.md) | Português (Brasil) | [Русский](README.ru.md)

> Esta é uma tradução resumida do [README em inglês](README.md), que é a versão de referência. Ela foi feita com a ajuda de IA. Achou um erro ou uma frase estranha? [Abra uma issue](https://github.com/Rare-Works/game-assets/issues) ou mande um PR.

Um servidor MCP com o qual um agente de IA (Claude, Codex, Cursor e outros) encontra assets gratuitos que combinam com o seu jogo, mostra as opções e coloca as escolhidas no projeto como assets provisórios. Quando a versão final fica pronta, ela entra no mesmo caminho, então não é preciso mudar o código. A licença e a origem de cada arquivo são verificadas e registradas.

Por padrão, só são usados assets CC0. Se você aceitar dar crédito aos autores, assets CC-BY também entram.

**Com Unity, Godot, Unreal ou Blender aberto e o nosso complemento gratuito ativado, o agente também pode colocar os assets direto na sua cena, mover e girar, sem outro MCP específico para a engine.**

Não é preciso baixar nada antes nem criar conta: a ferramenta pesquisa on-line e baixa só os arquivos que você coloca no jogo.

Há modelos 3D, sprites, tilesets, cenários, texturas, céus, interfaces, ícones, fontes, efeitos, animações, sons, músicas e vozes. As origens incluem Poly Haven, ambientCG, Quaternius, KayKit, Smithsonian, Sketchfab, cópias públicas de Kenney e OpenGameArt e [muitas outras](README.md#sources). Parte dos assets foi feita com IA: eles aparecem marcados quando o autor informa isso, e você pode pedir ao agente para deixá-los de fora.

A ferramenta também cria [cópias mais leves](README.md#optional-lower-detail-models) de modelos 3D pesados. Jogos em Unity, Godot, Unreal e three.js podem trocar para elas automaticamente quando o modelo está longe.

![Demonstração: uma pessoa pede ao agente para trocar uma cidade de blocos cinza por modelos low-poly](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

Quer ver o resultado? Em [ga.rare-works.com](https://ga.rare-works.com) estão os jogos de teste feitos com a ferramenta, cada um com o seu prompt. A maioria roda no navegador.

**[Entre no nosso Discord](https://discord.gg/wACuQ84bZr).** Mostre o que você está criando, peça ajuda a quem desenvolve a ferramenta e vote no que vamos adicionar em seguida.

## Instalação
Você precisa do [uv](https://docs.astral.sh/uv/getting-started/installation/) e do Python 3.12 ou mais recente (se não tiver, execute `uv python install 3.12`).

Ainda não tem o uv? Uma linha instala. Depois, abra um novo terminal.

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

Prefere npm? `npx -y @rare-works/game-assets-mcp` inicia a mesma ferramenta e também precisa do uv. É o nosso único pacote npm.

**Codex**, em `~/.codex/config.toml`:
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor e outros clientes MCP:**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
O arquivo de configuração do VS Code tem um formato um pouco diferente: use o [link de instalação com um clique](README.md#set-up) do README em inglês.

**Claude Desktop:** baixe o [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) e abra o arquivo. Não precisa instalar mais nada.

**Complementos para editores** (todos, menos o do Unreal, precisam do uv; o passo a passo está no [README em inglês](README.md#set-up)):

| Editor | Download |
|---|---|
| Blender 4.2 ou mais recente | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 ou mais recente | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 ou mais recente | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

Para outros clientes, veja [docs/install.md](docs/install.md). Opcional: com o [Blender](https://www.blender.org/download/) instalado, você tem prévias dos modelos 3D que não têm imagem, e arquivos FBX ou OBJ são convertidos para GLB.

## Chaves de API
Todas as origens funcionam sem chave, menos Poly Pizza e Sketchfab. Sem chave, só essas duas ficam desligadas; o resto funciona normalmente.

Não cole uma chave no chat nem a guarde em um arquivo do projeto. Execute estes comandos no seu próprio terminal, e a chave será salva no cofre de senhas do sistema:
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## O que pedir
Diga à IA, com palavras comuns, o que o jogo precisa. Você pode copiar estes prompts:

- "Encontre pixel art para uma vila medieval vista de cima: um tileset de 16 px, algumas casas e alguns personagens."
- "Encontre modelos 3D low-poly para um jogo espacial: uma nave, alguns planetas e rochas. Nada feito com IA."
- "Encontre texturas realistas: chão de floresta, muro de pedra e casca de árvore."
- "Encontre músicas e sons para um RPG de fantasia: um tema de cidade, um golpe de espada e passos."
- "Ainda não sei qual estilo eu quero. Prepare três diferentes para eu alternar entre eles dentro do jogo."

O agente pesquisa com palavras-chave em inglês, porque a maioria dos assets tem nome em inglês.

**Como o estilo continua o mesmo?** Não são só as palavras-chave que contam. A ferramenta guarda o estilo do jogo (pixel art, low-poly, realista, pintado), a visão, o tamanho dos tiles e imagens de referência. O que combina com isso, e o que vem de pacotes que o jogo já usa, aparece primeiro. A prévia mostra os candidatos ao lado de capturas de tela do seu jogo, e quem decide é você.

**Você também pode dizer:**
- "Adoro neon, não gosto de rabiscos e não quero nada feito com IA." O agente se oferece para lembrar esses gostos em todos os seus jogos. Eles ficam só no seu computador.
- "Mais devagar." Aí ele mostra um grupo por vez e espera a sua resposta. "Mais rápido" volta ao ritmo normal.
- "Mostre o que está no meu jogo." Você vê os assets colocados como cartões, cada um com um botão "Change this" para trocar. Marque quantos quiser e envie todos juntos. Ao terminar um trabalho, o agente mostra os cartões por conta própria.
- "O que no meu jogo foi feito com IA?" Você recebe uma lista, com base no que os autores informam. Ajuda quando uma loja como a Steam pergunta.
- "Nunca mais use o Sketchfab." Essa origem some das pesquisas até você mudar de ideia.
- "Encontre um personagem que ande, ataque e morra." Os que têm essas animações aparecem primeiro.
- "Faça esta vaca andar." Se um modelo de animal parado e sem esqueleto estiver em pé sobre quatro patas separadas, a ferramenta cria um esqueleto a partir da forma dele. Depois ele pode andar, correr, sentar ou dormir com uma biblioteca de animações gratuita. Também funciona com uma pessoa, um zumbi ou um goblin parados, se as pernas estiverem separadas e os braços afastados do corpo.
- "Faça uma versão leve desta árvore para quando ela estiver longe." Uma cópia com menos triângulos é criada ao lado do arquivo, e o original não muda. É preciso ter o [glTF Transform](https://gltf-transform.dev/cli), que é gratuito. Os vários níveis, a criação automática e os limites estão no [README em inglês](README.md#optional-lower-detail-models).
- "Junte as texturas deste modelo em um atlas." A ferramenta cria uma cópia que pode precisar de menos draw calls, só quando o cálculo mostra um ganho. Vale para modelos GLB sem animação ([detalhes](README.md#optional-texture-atlases)).
- "Quais texturas ocupam mais memória?" Você recebe uma estimativa, com as maiores primeiro, e quanto economizaria reduzindo cada uma à metade do tamanho ([detalhes](docs/texture-memory.md)). Com "Minha cena está pesada demais?" e o editor conectado, você vê quantas draw calls e triângulos ela usa e o que poderia reduzi-los ([detalhes](docs/scene-budgets.md)).

Para trocar automaticamente para as cópias leves: [three.js](docs/web-lod.md), [Godot](docs/godot-lod.md), [Unity](docs/unity-lods.md), [Unreal](docs/unreal-lod.md). Se um jogo em three.js tem muitos objetos fixos iguais, como cercas, [este script auxiliar](docs/web-instancing.md) desenha todos juntos.

## Trocar pelos assets finais
Quando a versão final fica pronta, o `asset_finalize` a coloca no mesmo caminho. Ele avisa se os pés de um sprite não estão mais no mesmo lugar, se um modelo 3D tem outro ponto de origem, tamanho ou direção, ou se faltam animações ou ossos. Se você concordar, ele corrige a posição, a origem e o tamanho na cópia do jogo. O seu próprio arquivo não é alterado. A versão modificada de um asset CC-BY mantém o crédito. O nome de um autor está errado? É só dizer: sem `path`, a ferramenta corrige apenas o crédito. O anterior era melhor? O `asset_restore` mostra o antigo e o novo lado a lado e coloca o antigo de volta no lugar. Ele também verifica a forma de um modelo final: se há faces viradas para dentro, de modo que se vê através de um lado, ou buracos pequenos, ele avisa e, com o seu sim, conserta a cópia do jogo.

## Sem agente
Para ver e escolher assets no navegador:
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine` pode ser `web`, `unity`, `godot`, `unreal`, `roblox` ou `other`. Se quiser só olhar, tire o `--project`.

Perdeu arquivos ou trocou de computador? Este comando baixa de novo os mesmos arquivos a partir do `game-assets.json`:
```
uvx game-assets restore --project path/to/game
```

## Licenças
- Por padrão, só CC0. Se você disser ao agente que dar crédito não é problema, ele também usa assets CC-BY (2.0 a 4.0) e OGA-BY 3.0.
- Os créditos necessários são escritos em `ASSET_CREDITS.md`. Coloque-os na tela de créditos do jogo.
- Assets BY-SA, GPL, não comerciais (NC) e sem derivações (ND) nunca são usados, nem os que têm licença pouco clara.
- A verificação só consegue ler o que o autor escreveu. Se algo parecer uma marca ou um jogo conhecido, confira você também. Isto não é aconselhamento jurídico.

## Feedback
Perguntas e ideias são bem-vindas nas [issues do GitHub](https://github.com/Rare-Works/game-assets/issues), em português também. O código usa a [licença MIT](LICENSE).

**Você cria assets?** Há dois jeitos de colocá-los na ferramenta: eles ficam no seu repositório do GitHub e a ferramenta os lê de lá ([envie o link](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml)), ou o seu pacote entra, com o seu nome, no nosso [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack) ([envie o link](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml)). [O guia para artistas](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md) (em inglês) compara os dois.

## Apoie o projeto
A ferramenta é gratuita e vai continuar assim. Se ela economizou o seu tempo, você pode [nos pagar um café](https://buymeacoffee.com/rareworks). Esse dinheiro nunca é para uso pessoal: ele paga os testes e os serviços necessários para desenvolver e oferecer a ferramenta. Uma estrela, um aviso de erro ou uma contribuição de código ajudam do mesmo jeito.
