import { readFileSync } from "node:fs";
import { build } from "rolldown";

await build({ input: "look.js", output: { file: "../../game_assets/look.min.js", format: "esm", minify: true, postBanner: readFileSync("banner.txt", "utf8") } });
