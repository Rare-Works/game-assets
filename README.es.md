# game-assets

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | Español | [Português (Brasil)](README.pt-BR.md) | [Русский](README.ru.md)

> Esta es una traducción abreviada del [README en inglés](README.md), que es la versión de referencia. Se hizo con ayuda de IA. ¿Ves un error o una frase rara? [Abre un issue](https://github.com/Rare-Works/game-assets/issues) o envía un PR.

Un servidor MCP con el que un agente de IA (Claude, Codex, Cursor y otros) encuentra recursos gratuitos que encajan con tu juego, te los enseña y los coloca en el proyecto como recursos provisionales. Cuando la versión final está lista, va en la misma ruta, así que no hay que cambiar el código. La licencia y el origen de cada archivo se comprueban y quedan anotados.

Por defecto solo usa recursos CC0. Si aceptas dar crédito a los autores, también usa recursos CC-BY.

**Con Unity, Godot, Unreal o Blender abierto y nuestro complemento gratuito activado, el agente también puede colocar los recursos directamente en tu escena, moverlos y girarlos, sin otro MCP específico para el motor.**

No hay que descargar nada antes ni crear una cuenta: busca en línea y solo descarga los archivos que colocas.

Incluye modelos 3D, sprites, tilesets, fondos, texturas, cielos, interfaces, iconos, fuentes, efectos, animaciones, sonidos, música y voces. Las fuentes son Poly Haven, ambientCG, Quaternius, KayKit, Smithsonian, Sketchfab, copias públicas de Kenney y OpenGameArt, y [muchas más](README.md#sources). Parte de los recursos está hecha con IA: aparecen marcados cuando el autor lo indica, y puedes pedirle al agente que los deje fuera.

También puede crear [copias más ligeras](README.md#optional-lower-detail-models) de modelos 3D pesados. Los juegos de Unity, Godot, Unreal y three.js pueden cambiar a ellas automáticamente cuando el modelo está lejos.

![Demostración: alguien le pide al agente que cambie un pueblo de bloques grises por modelos low-poly](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

¿Quieres ver el resultado? En [ga.rare-works.com](https://ga.rare-works.com) están los juegos de prueba hechos con la herramienta, cada uno con su prompt. La mayoría se juega en el navegador.

**[Únete a nuestro Discord](https://discord.gg/wACuQ84bZr).** Muestra lo que estás creando, pide ayuda a la persona que desarrolla la herramienta y vota qué añadimos después.

## Instalación
Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/) y Python 3.12 o posterior (si no lo tienes, ejecuta `uv python install 3.12`).

¿Aún no tienes uv? Se instala con una línea. Después, abre una terminal nueva.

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

¿Prefieres npm? `npx -y @rare-works/game-assets-mcp` inicia la misma herramienta y también necesita uv. Es nuestro único paquete de npm.

**Codex**, en `~/.codex/config.toml`:
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Cursor y otros clientes MCP:**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```
El archivo de configuración de VS Code tiene un formato algo distinto: usa el [enlace de instalación con un clic](README.md#set-up) del README en inglés.

**Claude Desktop:** descarga [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) y ábrelo. No hace falta instalar nada más.

**Complementos para editores** (todos menos el de Unreal necesitan uv; los pasos están en el [README en inglés](README.md#set-up)):

| Editor | Descarga |
|---|---|
| Blender 4.2 o posterior | [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) |
| Godot 4.2 o posterior | [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) |
| Unity 2022.3 o posterior | [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz) |
| Unreal 5.9 | [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip) |
| VS Code | [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix) |

Para otros clientes, consulta [docs/install.md](docs/install.md). Opcional: con [Blender](https://www.blender.org/download/) instalado obtienes vistas previas de los modelos 3D que no tienen imagen, y los archivos FBX u OBJ se convierten a GLB.

## Claves de API
Todas las fuentes funcionan sin clave, menos Poly Pizza y Sketchfab. Sin clave solo quedan desactivadas esas dos; todo lo demás funciona.

No pegues una clave en el chat ni la guardes en un archivo del proyecto. Ejecuta estos comandos en tu propia terminal y la clave se guardará en el almacén de contraseñas del sistema:
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
```

## Qué puedes pedir
Dile a tu IA con palabras normales lo que necesita el juego. Puedes copiar estos prompts:

- «Busca pixel art para un pueblo medieval visto desde arriba: un tileset de 16 px, algunas casas y algunos personajes».
- «Busca modelos 3D low-poly para un juego espacial: una nave, algunos planetas y rocas. Nada hecho con IA».
- «Busca texturas realistas: suelo de bosque, muro de piedra y corteza de árbol».
- «Busca música y sonidos para un RPG de fantasía: un tema para el pueblo, un golpe de espada y pasos».
- «Todavía no sé qué estilo quiero. Prepara tres distintos para poder cambiar entre ellos dentro del juego».

El agente busca con palabras clave en inglés, porque la mayoría de los recursos tienen nombre en inglés.

**¿Cómo mantiene un mismo estilo?** No se guía solo por las palabras clave. La herramienta recuerda el estilo del juego (pixel art, low-poly, realista, pintado), la vista, el tamaño de los tiles y las imágenes de referencia. Lo que encaja con eso, y lo que viene de packs que ya usas en el juego, aparece primero. La vista previa muestra los candidatos junto a capturas de tu juego, y decides tú.

**También puedes decir:**
- «Me encanta el neón, no me gustan los garabatos y no quiero nada hecho con IA». El agente te ofrece recordar esos gustos para todos tus juegos. Se guardan solo en tu ordenador.
- «Más despacio». Entonces te enseña un grupo cada vez y espera tu respuesta. Con «más rápido» vuelve al ritmo normal.
- «Enséñame lo que hay en mi juego». Verás los assets colocados como tarjetas, cada una con un botón «Change this» para cambiarlo. Marca todos los que quieras y envíalos juntos. Al terminar un trabajo, el agente las muestra por su cuenta.
- «¿Qué hay en mi juego hecho con IA?» Recibes una lista, según lo que indican los autores. Sirve cuando una tienda como Steam lo pregunta.
- «No uses nunca más Sketchfab». Esa fuente no vuelve a salir en las búsquedas hasta que cambies de idea.
- «Busca un personaje que camine, ataque y muera». Los que tienen esas animaciones salen primero.
- «Haz que esta vaca camine». Si un modelo de animal inmóvil y sin esqueleto está de pie sobre cuatro patas separadas, la herramienta le crea un esqueleto a partir de su forma. Después puede caminar, correr, sentarse o dormir con una biblioteca de animaciones gratuita. También funciona con una persona, un zombi o un goblin inmóviles, si tienen las piernas separadas y los brazos apartados del cuerpo.
- «Haz una versión ligera de este árbol para cuando esté lejos». Crea una copia con menos triángulos junto al archivo, y el original no cambia. Necesita [glTF Transform](https://gltf-transform.dev/cli), que es gratuito. Los distintos niveles, la creación automática y los límites se explican en el [README en inglés](README.md#optional-lower-detail-models).
- «Junta las texturas de este modelo en un atlas». Crea una copia que puede necesitar menos draw calls, solo si el cálculo indica una mejora. Funciona con modelos GLB sin animación ([más información](README.md#optional-texture-atlases)).
- «¿Qué texturas ocupan más memoria?» Recibes una estimación, con las más grandes primero, y lo que ahorraría reducirlas a la mitad de tamaño ([más información](docs/texture-memory.md)). Con «¿Mi escena es demasiado pesada?» y el editor conectado, ves cuántas draw calls y triángulos necesita y qué podría reducirlos ([más información](docs/scene-budgets.md)).

Para cambiar automáticamente a las copias ligeras: [three.js](docs/web-lod.md), [Godot](docs/godot-lod.md), [Unity](docs/unity-lods.md), [Unreal](docs/unreal-lod.md). Si un juego de three.js tiene muchos objetos fijos iguales, como vallas, [este script auxiliar](docs/web-instancing.md) los dibuja juntos.

## Poner los recursos finales
Cuando la versión final está lista, `asset_finalize` la pone en la misma ruta. Te avisa si los pies de un sprite ya no están en el mismo sitio, si un modelo 3D tiene otro punto de origen, tamaño u orientación, o si le faltan animaciones o huesos. Si estás de acuerdo, corrige la posición, el origen y el tamaño en la copia del juego. Tu propio archivo no se modifica. La versión modificada de un recurso CC-BY conserva su crédito. ¿El nombre de un autor está mal escrito? Dilo: sin `path`, la herramienta solo corrige el crédito. ¿Era mejor el anterior? `asset_restore` muestra el antiguo y el nuevo uno al lado del otro y vuelve a poner el antiguo en su sitio. También revisa la forma de un modelo final: si hay caras que miran hacia dentro, de modo que se ve a través de un lado, o agujeros pequeños, te lo dice y, con tu sí, repara la copia del juego.

## Sin agente
Para ver y elegir recursos en el navegador:
```
uvx game-assets browse --project path/to/game --engine web
```
`--engine` puede ser `web`, `unity`, `godot`, `unreal`, `roblox` u `other`. Si solo quieres mirar, quita `--project`.

¿Has perdido archivos o has cambiado de ordenador? Este comando vuelve a descargar los mismos archivos a partir de `game-assets.json`:
```
uvx game-assets restore --project path/to/game
```

## Licencias
- Por defecto, solo CC0. Si le dices al agente que no te importa dar crédito, también usa recursos CC-BY (de 2.0 a 4.0) y OGA-BY 3.0.
- Los créditos necesarios se escriben en `ASSET_CREDITS.md`. Inclúyelos en la pantalla de créditos de tu juego.
- Nunca usa recursos BY-SA, GPL, no comerciales (NC) ni sin obras derivadas (ND), y tampoco los que tienen una licencia poco clara.
- La comprobación solo puede leer lo que escribió el autor. Si algo se parece a una marca o a un juego conocido, compruébalo tú también. Esto no es asesoramiento legal.

## Comentarios
Las preguntas y las ideas son bienvenidas en los [issues de GitHub](https://github.com/Rare-Works/game-assets/issues), también en español. El código tiene [licencia MIT](LICENSE).

**¿Creas tus propios recursos?** Hay dos formas de que entren en la herramienta: se quedan en tu repositorio de GitHub y la herramienta los lee allí ([envía el enlace](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml)), o tu paquete entra con tu nombre en nuestro [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack) ([envía el enlace](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml)). [La guía para artistas](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md) (en inglés) compara las dos.

## Apoya el proyecto
La herramienta es gratuita y lo seguirá siendo. Si te ha ahorrado tiempo, puedes [invitarnos a un café](https://buymeacoffee.com/rareworks). Ese dinero nunca es para uso personal: paga las pruebas y los servicios necesarios para desarrollar y ofrecer la herramienta. Una estrella, avisar de un error o contribuir al código ayuda igual.
