"""Builds game-assets-vscode.vsix, the extension as VS Code installs it. A .vsix is a zip with two small lists in it.

    python scripts/make_vsix.py [folder]
"""
import json
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).parent.parent
TYPES = {".json": "application/json", ".js": "application/javascript", ".md": "text/markdown", ".png": "image/png", ".txt": "text/plain", ".vsixmanifest": "text/xml"}


def manifest(p):
    properties = {"Microsoft.VisualStudio.Code.Engine": p["engines"]["vscode"], "Microsoft.VisualStudio.Code.ExtensionKind": ",".join(p["extensionKind"]),
                  "Microsoft.VisualStudio.Services.Links.Source": p["repository"]["url"], "Microsoft.VisualStudio.Services.Content.Pricing": "Free"}
    assets = {"Microsoft.VisualStudio.Code.Manifest": "package.json", "Microsoft.VisualStudio.Services.Content.Details": "README.md",
              "Microsoft.VisualStudio.Services.Content.License": "LICENSE.txt", "Microsoft.VisualStudio.Services.Icons.Default": p["icon"]}
    return "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">', "<Metadata>",
        f'<Identity Language="en-US" Id={quoteattr(p["name"])} Version={quoteattr(p["version"])} Publisher={quoteattr(p["publisher"])}/>',
        f"<DisplayName>{escape(p['displayName'])}</DisplayName>", f'<Description xml:space="preserve">{escape(p["description"])}</Description>',
        f"<Tags>{escape(','.join(p['keywords']))}</Tags>", f"<Categories>{escape(','.join(p['categories']))}</Categories>", "<Properties>",
        *(f"<Property Id={quoteattr(k)} Value={quoteattr(v)}/>" for k, v in properties.items()), "</Properties>",
        "<License>extension/LICENSE.txt</License>", f"<Icon>extension/{p['icon']}</Icon>", "</Metadata>",
        '<Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>', "<Dependencies/>", "<Assets>",
        *(f'<Asset Type={quoteattr(k)} Path={quoteattr("extension/" + v)} Addressable="true"/>' for k, v in assets.items()), "</Assets>", "</PackageManifest>", ""])


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "game-assets-vscode.vsix"
    out.parent.mkdir(parents=True, exist_ok=True)
    tool = ROOT / "tools" / "vscode"
    package = json.loads((tool / "package.json").read_text(encoding="utf-8"))
    types = "".join(f'<Default Extension="{k}" ContentType="{v}"/>' for k, v in TYPES.items())
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'<?xml version="1.0" encoding="utf-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">{types}</Types>\n')
        z.writestr("extension.vsixmanifest", manifest(package))
        for name in ("package.json", "extension.js", "README.md"):
            z.write(tool / name, f"extension/{name}")
        z.write(ROOT / ".claude-plugin" / "icon.png", f"extension/{package['icon']}")
        z.write(ROOT / "LICENSE", "extension/LICENSE.txt")
    print(f"{out}: {out.stat().st_size // 1024} KB")
