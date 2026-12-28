"""Bundle the existing practice client into one file. No npm or server required."""
import base64
import json
from pathlib import Path
import re
import sys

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
    sys.path.insert(0, str(ROOT))
    from tools.showcase_data import fixtures
    data = json.dumps(fixtures(), separators=(",", ":")).replace("<", r"\u003c")
    html = (CLIENT / "index.html").read_text("utf8")
    html = replace(html, "PvM TCG · Collections &amp; League", "PvM TCG · Round 2 Offline Showcase")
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

    html = replace(html, "<body>", '<body><script type="application/json" id="fixtures">' + data + '</script>')
    html = replace(html, "</head>", """<style>
      #eventBar:not([hidden]){flex-wrap:wrap;background:linear-gradient(110deg,#131e30,#21283a,#111d2c)}
      #persona{appearance:auto;padding:10px 12px;border:1px solid #85704e;border-radius:8px;color:#ffe0a6;
        background:#0b1524;max-width:100%;font-size:14px}
      #eventBar .practiceIdentity{display:grid;text-align:left;gap:2px}
      .practiceIdentity small{color:#ebc783;letter-spacing:1.6px;font-size:10px}
      @media(max-width:720px){#eventBar .practiceIdentity{width:100%;text-align:center}
        #persona{font-size:13px;padding:9px 5px}}
    </style></head>""")
    # Named modules preserve cycles and live imports even on file:// origins.
    modules = {}
    for path in [*sorted(CLIENT.glob("*.js")), ROOT / "tools/offline.js"]:
        code = path.read_text("utf8")
        if path.name == "preview.js":
            code = replace(code, "function practiceHand(", "export function practiceHand(")
        if path.name == "navigation.js":
            catalogue = (ROOT / "data/base-set.json").read_bytes()
            code = replace(code, "'/data/base-set.json'", "'" + uri("application/json", catalogue) + "'")
            code = replace(code, "import { practiceBar, practiceDrops } from './preview.js';",
                           "import { practiceBar } from './offline.js';")
            code = replace(code, "if(isDemo())return practiceDrops();", "")
            code = replace(code, "{character:'Noir',username:'Noir',playerId:'Noir'}", "state.preview.user")
        if path.name == "site.js":
            code = replace(code, "from './preview.js'", "from './offline.js'")
            code = replace(code, "practiceEvent(state.cards,await sample(state.cards))", "practiceEvent(state.cards)")
            code = replace(code, "Practice event · Saved in this browser", "Offline showcase · Simulated rewards")
        if path.name == "claims.js":
            code = replace(code, '<button value="request">Request evidence</button>', "")
            code = replace(code, "Register for this event to submit drops.",
                           "Sample screenshots only. Use the local server for new uploads.")
        if path.name == "league.js":
            code = replace(code, "Try the incoming offer below. Outgoing offers expire at round end.",
                           "Switch to Mimi for organiser controls or switch captains to answer a trade.")
        if path.name == "binder.js":
            code = replace(code, "/data/designs/${esc(c.id)}/${face}${rev}", "${c.offline[face]}")
        if path.name == "inspect.js":
            code = replace(code, "/data/designs/'+esc(c.id)+'/back'+rev+'", "'+c.offline.back+'")
        code = re.sub(r"""(from\s+['"])\./""", r"\1pvm/", code)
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
