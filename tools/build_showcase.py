"""Bundle the existing practice client into one file. No npm or server required."""
import base64
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "participant"
OUTPUT = ROOT / "dist/pvm-tcg-showcase.html"


def uri(mime, data):
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r}")
    return text.replace(old, new)


def build():
    html = (CLIENT / "index.html").read_text("utf8")
    html = replace(html, "/participant/crest.svg", uri("image/svg+xml", (CLIENT / "crest.svg").read_bytes()))
    for name in ("site", "emporium"):
        css = (CLIENT / (name + ".css")).read_text("utf8")
        for path, mime in (("/renderer/cinzel.woff2", "font/woff2"), ("ridge.svg", "image/svg+xml"),
                           ("art.webp", "image/webp")):
            css = css.replace(path, uri(mime, ((ROOT / path[1:]) if path.startswith("/") else CLIENT / path).read_bytes()))
        assets = re.findall(r"url\(([^)]+)\)", css)
        if any(not value.strip(" '\"").startswith(("data:", "#")) for value in assets):
            raise ValueError("Unexpected external stylesheet asset")
        html = replace(html, f'<link rel="stylesheet" href="/participant/{name}.css">', f"<style>{css}</style>")

    # Named modules preserve cycles and live imports even on file:// origins.
    modules = {}
    for path in sorted(CLIENT.glob("*.js")):
        code = path.read_text("utf8")
        code = re.sub(r"""(from\s+['"])\./""", r"\1pvm/", code)
        if path.name == "navigation.js":
            data = (ROOT / "data/base-set.json").read_bytes()
            code = replace(code, "'/data/base-set.json'", "'" + uri("application/json", data) + "'")
        if path.name == "model.js":
            # Some file origins lack WebCrypto. Use the fixed legacy sample there.
            code = replace(code, "state.legacy.includes(id)?id:", "!crypto.subtle||state.legacy.includes(id)?id:")
        modules["pvm/" + path.name] = uri("text/javascript", code.encode())
    binder = (ROOT / "renderer/pvm-binder.js").read_text("utf8")
    html = replace(html, '<script src="/renderer/pvm-binder.js"></script>', f"<script>{binder}</script>")
    html = replace(html, "Loading collection…",
                   "Loading collection… If this message stays here, save the HTML file and open it "
                   "in a current Chrome, Firefox, Edge or Safari browser.")
    mapping = json.dumps({"imports": modules})
    html = replace(html, '<script type="module" src="/participant/site.js"></script>',
                   f'<script type="importmap">{mapping}</script>\n<script type="module">import "pvm/site.js"</script>')
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(html, encoding="utf8")
    return OUTPUT


if __name__ == "__main__":
    print(build())
