"""Clannie showcase builder: single-file offline HTML exporter and seeded local server.

Usage:
  python -m backend.showcase export [--out dist/pvm-tcg-showcase.html]
  python -m backend.showcase serve [--port 8001] [--reset]
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import secrets
import shutil
from time import time
from unittest.mock import patch

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from PIL import Image, ImageDraw
from starlette.datastructures import Headers, UploadFile
import uvicorn

from backend import catalogue as library, claims, collector, discovery, events, finishes, league
from backend.accounts import approve, digest, normalize
from backend.collection import Collection
from backend.competition import authorize
from backend.discord_login import resolve as resolve_discord
from backend.local import ROOT, make_app, seed as seed_fixture
from backend.moderation import set_role
from backend.recovery import verify as verify_database

PARTICIPANT_MODULES = (
    "model.js", "finishes.js", "navigation.js", "binder.js", "inspect.js",
    "goblin-art.js", "emporium.js", "packs.js", "hiscores.js", "admin.js",
    "events.js", "claims.js", "drop-admin.js", "reforge.js", "league.js",
    "preview.js", "site.js",
)

OFFLINE_PREAMBLE = r"""
(() => {
  // Safe storage & history shims for file://, Safari, and Discord/mobile webviews.
  try {
    const k = '__pvm_test__';
    window.localStorage.setItem(k, '1');
    window.localStorage.removeItem(k);
  } catch {
    const mem = new Map();
    Object.defineProperty(window, 'localStorage', {
      configurable: true,
      value: {
        getItem: k => (mem.has(String(k)) ? mem.get(String(k)) : null),
        setItem: (k, v) => { mem.set(String(k), String(v)); },
        removeItem: k => { mem.delete(String(k)); },
        clear: () => { mem.clear(); }
      }
    });
  }
  for (const fn of ['pushState', 'replaceState']) {
    const orig = history[fn]?.bind(history);
    if (!orig) continue;
    history[fn] = (st, title, url) => {
      try { return orig(st, title, url); }
      catch {
        if (typeof url === 'string' && url.includes('#')) {
          try { location.hash = url.slice(url.indexOf('#')); } catch {}
        }
      }
    };
  }
  if (!globalThis.crypto) globalThis.crypto = {};
  if (!crypto.getRandomValues) {
    crypto.getRandomValues = arr => {
      for (let i = 0; i < arr.length; i++) arr[i] = Math.floor(Math.random() * 256);
      return arr;
    };
  }
  if (!crypto.randomUUID) {
    crypto.randomUUID = () => {
      const b = crypto.getRandomValues(new Uint8Array(16));
      b[6] = (b[6] & 0x0f) | 0x40;
      b[8] = (b[8] & 0x3f) | 0x80;
      const h = [...b].map(x => x.toString(16).padStart(2, '0')).join('');
      return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`;
    };
  }
  // Pure-JS HMAC-SHA256 fallback when WebCrypto subtle is unavailable (e.g. non-HTTPS / iOS file://).
  if (!crypto.subtle) {
    const K = new Uint32Array([
      0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
      0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
      0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
      0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
      0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
      0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
      0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
      0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
    ]);
    const rotr = (x, n) => (x >>> n) | (x << (32 - n));
    function sha256(msg) {
      const l = msg.length, bitHi = Math.floor((l * 8) / 0x100000000), bitLo = (l * 8) >>> 0;
      const padLen = ((l + 9 + 63) >> 6) << 6;
      const buf = new Uint8Array(padLen);
      buf.set(msg); buf[l] = 0x80;
      const dv = new DataView(buf.buffer);
      dv.setUint32(padLen - 8, bitHi, false);
      dv.setUint32(padLen - 4, bitLo, false);
      let h0=0x6a09e667,h1=0xbb67ae85,h2=0x3c6ef372,h3=0xa54ff53a,h4=0x510e527f,h5=0x9b05688c,h6=0x1f83d9ab,h7=0x5be0cd19;
      const w = new Uint32Array(64);
      for (let off = 0; off < padLen; off += 64) {
        for (let i = 0; i < 16; i++) w[i] = dv.getUint32(off + i * 4, false);
        for (let i = 16; i < 64; i++) {
          const s0 = rotr(w[i-15],7) ^ rotr(w[i-15],18) ^ (w[i-15] >>> 3);
          const s1 = rotr(w[i-2],17) ^ rotr(w[i-2],19) ^ (w[i-2] >>> 10);
          w[i] = (w[i-16] + s0 + w[i-7] + s1) >>> 0;
        }
        let a=h0,b=h1,c=h2,d=h3,e=h4,f=h5,g=h6,h=h7;
        for (let i = 0; i < 64; i++) {
          const S1 = rotr(e,6) ^ rotr(e,11) ^ rotr(e,25);
          const ch = (e & f) ^ ((~e) & g);
          const t1 = (h + S1 + ch + K[i] + w[i]) >>> 0;
          const S0 = rotr(a,2) ^ rotr(a,13) ^ rotr(a,22);
          const maj = (a & b) ^ (a & c) ^ (b & c);
          const t2 = (S0 + maj) >>> 0;
          h=g; g=f; f=e; e=(d + t1) >>> 0; d=c; c=b; b=a; a=(t1 + t2) >>> 0;
        }
        h0=(h0+a)>>>0; h1=(h1+b)>>>0; h2=(h2+c)>>>0; h3=(h3+d)>>>0;
        h4=(h4+e)>>>0; h5=(h5+f)>>>0; h6=(h6+g)>>>0; h7=(h7+h)>>>0;
      }
      const out = new Uint8Array(32), odv = new DataView(out.buffer);
      [h0,h1,h2,h3,h4,h5,h6,h7].forEach((v, i) => odv.setUint32(i * 4, v, false));
      return out;
    }
    function hmacSha256(keyBytes, dataBytes) {
      let k = keyBytes instanceof Uint8Array ? keyBytes : new Uint8Array(keyBytes);
      if (k.length > 64) k = sha256(k);
      const ipad = new Uint8Array(64), opad = new Uint8Array(64);
      ipad.fill(0x36); opad.fill(0x5c);
      for (let i = 0; i < k.length; i++) { ipad[i] ^= k[i]; opad[i] ^= k[i]; }
      const inner = new Uint8Array(64 + dataBytes.length);
      inner.set(ipad); inner.set(dataBytes, 64);
      const ih = sha256(inner);
      const outer = new Uint8Array(64 + 32);
      outer.set(opad); outer.set(ih, 64);
      return sha256(outer).buffer;
    }
    crypto.subtle = {
      async importKey(_fmt, raw) { return new Uint8Array(raw); },
      async sign(_alg, key, data) { return hmacSha256(key, new Uint8Array(data)); }
    };
  }
  const origFetch = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input?.url || '';
    if (url.endsWith('/data/base-set.json') || url === 'data/base-set.json') {
      return new Response(JSON.stringify(window.__PVM_OFFLINE_CATALOGUE__), {
        status: 200,
        headers: { 'Content-Type': 'application/json' }
      });
    }
    if (!origFetch) throw new Error('Offline showcase mode');
    return origFetch(input, init);
  };
})();
"""

OFFLINE_TOUR_WIDGET = r"""
<style>
  .pvmTourDock {
    position: fixed; right: 14px; bottom: 14px; z-index: 40;
    font: 13px/1.4 system-ui, sans-serif; color: #f5f0e5;
    transition: opacity .15s;
  }
  body:has(dialog[open]) .pvmTourDock { opacity: .18; pointer-events: none; }
  .pvmTourPill {
    background: linear-gradient(135deg, #1b1630, #0e1729);
    color: #fde68a; border: 1px solid #eab30899; border-radius: 999px;
    padding: 8px 14px; font-weight: 700; cursor: pointer;
    box-shadow: 0 8px 24px #000a;
  }
  .pvmTourPill:hover { border-color: #fde047; color: #fff; }
  .pvmTourCard {
    width: min(330px, calc(100vw - 28px));
    background: #0d1424f5; border: 1px solid #eab30888; border-radius: 14px;
    padding: 12px; box-shadow: 0 14px 36px #000c; backdrop-filter: blur(8px);
  }
  .pvmTourHead { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }
  .pvmTourHead strong { color: #fde68a; font-size: 13px; letter-spacing: .03em; }
  .pvmTourClose {
    background: transparent; border: 1px solid #ffffff29; color: #cbd5e1;
    border-radius: 8px; padding: 2px 8px; cursor: pointer;
  }
  .pvmTourList { display: grid; gap: 5px; margin-top: 8px; }
  .pvmTourList button {
    text-align: left; background: #162036; color: #f1f5f9;
    border: 1px solid #334155; border-radius: 9px; padding: 7px 10px;
    font-size: 12.5px; cursor: pointer; transition: border-color .15s, background .15s;
  }
  .pvmTourList button:hover { background: #1e2b48; border-color: #eab308aa; }
  .pvmTourList button b { color: #fde68a; }
  .pvmTourHint { margin: 6px 0 0; font-size: 11.5px; color: #94a3b8; }
</style>
<aside class="pvmTourDock" id="pvmTourDock" aria-label="Showcase shortcuts">
  <button type="button" class="pvmTourPill" id="pvmTourOpen" hidden>✦ Clannie Tour</button>
  <div class="pvmTourCard" id="pvmTourCard">
    <div class="pvmTourHead">
      <strong>✦ CLANNIE SHOWCASE TOUR</strong>
      <span>
        <button type="button" class="pvmTourClose" id="pvmTourDl" title="Download standalone HTML file">⬇ Save .html</button>
        <button type="button" class="pvmTourClose" id="pvmTourMin" aria-label="Minimize tour">Minimize</button>
      </span>
    </div>
    <p class="pvmTourHint">Offline single-file preview · Progress saves locally in your browser.</p>
    <div class="pvmTourList">
      <button type="button" data-tour="spotlight"><b>1 · Rip Spotlight Pack</b> — Full-Art card + Sealed Prismatic Joker</button>
      <button type="button" data-tour="joker48"><b>2 · Joker Fake-Out</b> — Jump to Click #48, click twice for pillar troll</button>
      <button type="button" data-tour="emporium"><b>3 · Goblin's Emporium™</b> — Try the fake MTX flash-sale checkout</button>
      <button type="button" data-tour="bingo"><b>4 · 3D Bingo Binder</b> — All 52 bosses + hover/drag 3D foil tilt</button>
      <button type="button" data-tour="league"><b>5 · Team League</b> — Trade, reforge 3× set &amp; play 5-card blind poker</button>
      <button type="button" data-tour="union"><b>6 · Release Jokers &amp; Union Party</b> — Unseal Jokers + Local 777 win</button>
      <button type="button" data-tour="reset"><b>↺ Reset Demo</b> — Restore all practice packs &amp; sealed state</button>
    </div>
  </div>
</aside>
<script>window.__PVM_CLEAN_HTML__ = '<!doctype html>\n' + document.documentElement.outerHTML;</script>
<script type="module">
  import { $, go, refresh, run, state, status } from 'pvm/navigation.js';
  import { openPackAndInspect } from 'pvm/packs.js';
  import { emporium } from 'pvm/emporium.js';
  import { leaguePanel } from 'pvm/league.js';

  const openBtn = $('pvmTourOpen'), card = $('pvmTourCard');
  $('pvmTourMin').onclick = () => { card.hidden = true; openBtn.hidden = false; };
  openBtn.onclick = () => { openBtn.hidden = true; card.hidden = false; };
  $('pvmTourDl').onclick = () => {
    const blob = new Blob([window.__PVM_CLEAN_HTML__], { type: 'text/html;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'pvm-tcg-showcase.html';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  };

  async function ensureSpotlightSpread() {
    if ($('emporium')) $('emporium').close();
    const existing = document.querySelector('[aria-label="Knock on the sealed card"]');
    if (existing) return existing;
    if ($('modal').open) $('modal').close();
    let spot = state.data?.packs?.find(p => p.id === 'practice-0');
    if (!spot && state.preview) {
      // Re-open the Amascut spotlight spread even if already opened earlier.
      const res = state.preview.open('practice-0');
      await refresh();
      const { show } = await import('pvm/navigation.js');
      go('packs');
      await openPackAndInspect(res.pack);
    } else if (spot) {
      go('packs');
      await openPackAndInspect(spot);
    }
    const skip = $('skipDeal');
    if (skip) skip.click();
    return document.querySelector('[aria-label="Knock on the sealed card"]');
  }

  card.addEventListener('click', e => {
    const action = e.target.closest('[data-tour]')?.dataset.tour;
    if (!action) return;
    run(async () => {
      if (action === 'spotlight') {
        if ($('emporium')) $('emporium').close();
        if ($('modal').open) $('modal').close();
        const spot = state.data?.packs?.find(p => p.spotlight) || state.data?.packs?.[0];
        if (spot) {
          go('packs');
          await openPackAndInspect(spot);
        } else {
          const res = state.preview.open('practice-0');
          go('packs');
          await openPackAndInspect(res.pack);
        }
      } else if (action === 'joker48') {
        if (state.eventList[0]?.jokersReleased) {
          status('Jokers are already unsealed! Click "Reset Demo" to re-seal the sleeve.');
          return;
        }
        const sleeve = await ensureSpotlightSpread();
        if (sleeve) {
          for (let i = 0; i < 48; i++) sleeve.click();
          sleeve.focus({ preventScroll: true });
          status('At Click #48 ("The seal begins to crack.") — click the black sleeve twice!');
        }
      } else if (action === 'emporium') {
        if ($('modal').open) $('modal').close();
        emporium.open();
      } else if (action === 'bingo') {
        if ($('emporium')) $('emporium').close();
        if ($('modal').open) $('modal').close();
        state.deck = 'All';
        state.page = 0;
        go('team');
      } else if (action === 'league') {
        if ($('emporium')) $('emporium').close();
        await leaguePanel();
      } else if (action === 'union') {
        if ($('emporium')) $('emporium').close();
        if ($('modal').open) $('modal').close();
        await state.preview.command('events/practice/release-jokers');
        await refresh();
        emporium.open();
        status('Prismatic Jokers unsealed! Check My Binder → Prismatic after the union party.');
      } else if (action === 'reset') {
        if ($('emporium')) $('emporium').close();
        if ($('modal').open) $('modal').close();
        state.preview.reset();
        state.page = 0;
        state.deck = 'Bronze';
        state.section = 'packs';
        await refresh();
        status('Demo reset — fresh packs and sealed Joker restored.');
      }
    });
  });
</script>
"""


def _data_uri(path: Path, mime: str) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def build_offline_html() -> str:
    """Compile a single-file offline HTML demo directly from the live repo assets."""
    catalogue_data = json.loads(library.BASE.read_text(encoding="utf-8"))
    catalogue_data["finishes"] = finishes.catalogue_metadata()

    site_css = (ROOT / "participant/site.css").read_text(encoding="utf-8")
    site_css = site_css.replace(
        "url('/renderer/cinzel.woff2')",
        f"url('{_data_uri(ROOT / 'renderer/cinzel.woff2', 'font/woff2')}')",
    ).replace(
        "url(ridge.svg)",
        f"url('{_data_uri(ROOT / 'participant/ridge.svg', 'image/svg+xml')}')",
    ).replace(
        "url(art.webp)",
        f"url('{_data_uri(ROOT / 'participant/art.webp', 'image/webp')}')",
    )
    emporium_css = (ROOT / "participant/emporium.css").read_text(encoding="utf-8")
    binder_js = (ROOT / "renderer/pvm-binder.js").read_text(encoding="utf-8")
    crest_uri = _data_uri(ROOT / "participant/crest.svg", "image/svg+xml")

    imports = {}
    import_re = re.compile(r"""(\bfrom\s+['"])\./([^'"]+['"])""")
    dynamic_re = re.compile(r"""(\bimport\(\s*['"])(?:\./|/participant/)([^'"]+['"]\s*\))""")
    for name in PARTICIPANT_MODULES:
        src = (ROOT / "participant" / name).read_text(encoding="utf-8")
        src = import_re.sub(r"\1pvm/\2", src)
        src = dynamic_re.sub(r"\1pvm/\2", src)
        b64 = base64.b64encode(src.encode("utf-8")).decode("ascii")
        imports[f"pvm/{name}"] = f"data:text/javascript;base64,{b64}"

    import_map_json = json.dumps({"imports": imports}, indent=2)
    catalogue_json = json.dumps(catalogue_data, ensure_ascii=False, separators=(",", ":"))

    html = (ROOT / "participant/index.html").read_text(encoding="utf-8")
    head_replacement = (
        f'<link rel="icon" href="{crest_uri}" type="image/svg+xml">\n'
        f"<script type=\"importmap\">\n{import_map_json}\n</script>\n"
        f"<style>\n{site_css}\n{emporium_css}\n</style>\n"
        f"<script>\nwindow.__PVM_OFFLINE_CATALOGUE__ = {catalogue_json};\n{OFFLINE_PREAMBLE}\n</script>"
    )
    html = re.sub(
        r'<link rel="icon"[^>]*>\s*<link rel="stylesheet" href="/participant/site\.css">\s*<link rel="stylesheet" href="/participant/emporium\.css">',
        lambda _: head_replacement,
        html,
        count=1,
    )
    scripts_replacement = (
        f"<script>\n{binder_js}\n</script>\n"
        f'<script type="module">\nimport "pvm/site.js";\n</script>\n'
        f"{OFFLINE_TOUR_WIDGET}"
    )
    html = re.sub(
        r'<script src="/renderer/pvm-binder\.js"></script>\s*<script type="module" src="/participant/site\.js"></script>',
        lambda _: scripts_replacement,
        html,
        count=1,
    )
    return html


def export_offline_html(destination: Path) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    html = build_offline_html()
    destination.write_text(html, encoding="utf-8")
    return destination


def _png_data_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _draw_boss_card_faces(title: str, subtitle: str, material: str, rank: str, suit: str,
                          number: int, flavour: str, palette: tuple[str, str, str]) -> dict[str, str]:
    """Render clean procedural front, thumb, and back PNG data URIs for pvm-design-1 install."""
    symbols = {"Spades": "♠", "Diamonds": "♦", "Hearts": "♥", "Clubs": "♣", "Wildcard": "✦"}
    sym = symbols.get(suit, "✦")
    w, h = 600, 800
    front = Image.new("RGB", (w, h), "#0b0d18")
    d = ImageDraw.Draw(front)
    c0, c1, c2 = palette
    d.rounded_rectangle([8, 8, w - 9, h - 9], radius=24, fill="#0d0f1d", outline=c0, width=8)
    d.rounded_rectangle([22, 22, w - 23, h - 23], radius=16, outline=c1, width=2)
    # Header
    d.rounded_rectangle([34, 34, w - 35, 110], radius=12, fill="#161428", outline=c1, width=2)
    d.rounded_rectangle([44, 44, 88, 100], radius=8, fill=c0, outline=c1, width=2)
    d.text((54, 52), f"{rank[:1] if rank != '10' else '10'}{sym}", fill="#fde047")
    d.text((112, 48), title.upper(), fill="#f8fafc")
    d.text((112, 76), subtitle, fill=c2)
    # Art window with geometric boss arena motif
    d.rounded_rectangle([34, 122, 566, 512], radius=12, fill="#09131f", outline=c1, width=3)
    for r in range(210, 30, -36):
        d.ellipse([300 - r, 316 - r * 0.72, 300 + r, 316 + r * 0.72], outline=c0, width=2)
    d.polygon([(125, 448), (475, 448), (520, 500), (80, 500)], fill="#1e1b2e", outline=c1)
    d.polygon([(300, 178), (358, 285), (332, 412), (268, 412), (242, 285)], fill="#13182a", outline=c2)
    d.ellipse([274, 222, 326, 274], fill=c0, outline="#fde047", width=3)
    # Tier ribbon
    d.rounded_rectangle([34, 524, 566, 558], radius=17, fill=c0)
    d.text((150, 534), f"{material.upper()} TIER  •  {rank.upper()} OF {suit.upper()}", fill="#090a0f")
    # Provenance box (matches PvMBinder.stamp coordinates: left 23.333%, top 73%)
    d.rounded_rectangle([34, 570, 566, 746], radius=12, fill="#090a12", outline=c2, width=2)
    for idx, (left_lbl, right_lbl) in enumerate((("COLLECTOR", "SOURCE"), ("EVENT", "SUIT"), ("TIMESTAMP", "CARD RANK"))):
        y = 592 + idx * 26
        d.text((54, y), left_lbl, fill="#fcd34d")
        d.text((324, y), right_lbl, fill="#fcd34d")
    d.text((416, 618), f"• {suit}", fill="#e2e8f0")
    d.text((416, 644), f"• {rank}", fill="#e2e8f0")
    d.line([(54, 676), (546, 676)], fill="#334155", width=1)
    d.text((64, 696), flavour[:72], fill="#cbd5e1")
    if len(flavour) > 72:
        d.text((64, 716), flavour[72:144], fill="#cbd5e1")
    d.text((42, 762), "PvM TCG • CLAN SHOWCASE", fill="#94a3b8")
    num_label = f"{number}/260" if number > 260 else f"{number:03d}/260"
    d.text((470, 762), f"CARD {num_label}", fill="#fde68a")

    thumb = front.resize((300, 400), Image.Resampling.LANCZOS)

    back = Image.new("RGB", (w, h), "#090a14")
    bd = ImageDraw.Draw(back)
    bd.rounded_rectangle([20, 20, w - 21, h - 21], radius=20, outline="#eab308", width=6)
    bd.ellipse([140, 240, 460, 560], outline=c0, width=4)
    bd.ellipse([190, 290, 410, 510], fill="#121428", outline="#fde047", width=3)
    bd.text((262, 378), "PvM TCG", fill="#fde047")
    bd.text((245, 410), "WINTER LEAGUE", fill="#cbd5e1")

    return {
        "front": _png_data_uri(front),
        "thumb": _png_data_uri(thumb),
        "back": _png_data_uri(back),
    }


def _make_loot_screenshot(rsn: str, boss: str, item: str, timestamp: str, accent: str = "#f59e0b") -> bytes:
    """Create a synthetic RS3 drop broadcast screenshot PNG for the review queue demo."""
    img = Image.new("RGB", (960, 540), "#0b1220")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 959, 539], outline="#334155", width=3)
    # Arena floor & golden loot beam
    d.polygon([(140, 430), (820, 430), (920, 535), (40, 535)], fill="#172033", outline="#293548")
    d.polygon([(452, 80), (508, 80), (548, 455), (412, 455)], fill="#fde04733")
    d.ellipse([410, 432, 550, 476], fill=accent, outline="#fef08a", width=3)
    # Chatbox broadcast strip
    d.rounded_rectangle([24, 350, 680, 512], radius=10, fill="#090d16", outline="#eab308", width=2)
    d.text((42, 366), f"[{timestamp[11:19]} UTC] {boss} defeated!", fill="#94a3b8")
    d.text((42, 398), f"News: {rsn} has received {item} drop!", fill="#fde047")
    d.text((42, 430), f"Loot beam: Rainbow (Golden) • Value: 1,420,000,000 coins", fill="#34d399")
    d.text((42, 464), "PvM TCG synthetic demonstration screenshot (no live player data)", fill="#64748b")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _install_showcase_designs(store: Collection, tmp_dir: Path) -> None:
    specs = [
        ("base-209", "Igneous Ful • Hard Mode",
         "Flawless Hard Mode — nobody stood in the geothermal pillar this time.",
         ("#dc2626", "#fbbf24", "#f97316")),
        ("base-009", "Araxyte Hive • Darkness Path",
         "Mirrorback spawned under the web shield. Classic.",
         ("#b45309", "#fde68a", "#f59e0b")),
        ("base-163", "The Bound • Erebus Rift",
         "Time Warp snapped right back into three lightning walls.",
         ("#0d9488", "#99f6e4", "#38bdf8")),
        ("base-223", "The Warden • Heart of Gielinor",
         "2449% enrage streak — risked the dormant Staff of Sliske and lived.",
         ("#b91c1c", "#fde047", "#34d399")),
        ("base-278", "The Devourer • Elder God Joker",
         "“Relax, I’ll Intercept you!” — He did not have Barricade either.",
         ("#a855f7", "#fde047", "#f472b6")),
    ]
    with store.connect() as rdb:
        rows = {
            design_id: dict(rdb.execute("SELECT * FROM card_designs WHERE design_id=?", (design_id,)).fetchone())
            for design_id, *_ in specs
        }
    for design_id, subtitle, flavour, palette in specs:
        row = rows[design_id]
        title, material, frame = row["title"], row["material"], row["frame"]
        rank, suit, number = row["rank"], row["suit"], row["number"]
        faces = _draw_boss_card_faces(title, subtitle, material, rank, suit, number, flavour, palette)
        num_str = f"{number}/260"
        payload = {
            "format": "pvm-design-1",
            "designId": design_id,
            "frame": frame,
            "layout": "window",
            "fields": {
                "title": title,
                "subtitle": subtitle,
                "material": material,
                "rank": rank,
                "suit": suit,
                "number": num_str,
                "flavour": flavour,
            },
            **faces,
        }
        p = tmp_dir / f"{design_id}.design.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        library.install(store, p)


def seed_showcase(db_path: Path, *, reset: bool = False) -> dict:
    """Create or load a rich, invariant-verified local clan showcase database."""
    meta_path = Path(str(db_path) + ".personas.json")
    if reset:
        for suffix in ("", "-wal", "-shm", ".teams", ".teams-wal", ".teams-shm", ".personas.json"):
            Path(str(db_path) + suffix).unlink(missing_ok=True)
        for folder_suffix in (".assets", ".evidence"):
            d = Path(str(db_path) + folder_suffix)
            if d.exists():
                shutil.rmtree(d)

    if db_path.is_file() and meta_path.is_file():
        store = Collection(db_path)
        return {"store": store, "meta": json.loads(meta_path.read_text(encoding="utf-8"))}

    db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    store = Collection(db_path)
    seed_fixture(store)

    tmp_dir = db_path.parent / "_seed_tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(mode=0o700, parents=True)

    try:
        # Install custom illustrated Studio designs BEFORE creating the collector event,
        # and mark non-Joker designs ready while keeping base-278 (Amascut Joker) spoiler-sealed!
        _install_showcase_designs(store, tmp_dir)

        roster_spec = [
            ("9000000001", "Noir", "Nightfall", "admin", True, True, "IGL / Base Tank"),
            ("9000000002", "Ash", "Nightfall", "member", False, True, "DPS / Necro"),
            ("9000000003", "Zez PvM", "Nightfall", "member", False, False, "AFK GWD2 & Croesus"),
            ("9000000004", "Ember", "Dawn Guard", "member", True, True, "AoD & Zammy Lead"),
            ("9000000005", "Vela", "Dawn Guard", "member", False, False, "Solak & Vorago"),
            ("9000000006", "LootGoblin99", "Shadow Clan", "member", True, False, "Trust me bro"),
        ]

        now_epoch = int(time())
        personas = {}
        for uid, rsn, team_name, sys_role, is_captain, is_verifier, role_answer in roster_spec:
            token = f"showcase-{normalize(rsn).lower().replace(' ', '-')}-{secrets.token_hex(8)}"
            code = "1234567890"
            with store.connect(write=True) as db:
                username = resolve_discord(db, uid, now_epoch)
                db.execute("INSERT INTO sessions VALUES(?,?,?)",
                           (digest(token), username, now_epoch + 90 * 86400))
                db.execute("INSERT INTO link_requests VALUES(?,?,?,?)",
                           (username, normalize(rsn), digest(code), now_epoch + 900))
            approve(store, username, rsn, code, None)
            if sys_role != "member":
                set_role(store, rsn, sys_role)
            with store.connect() as db:
                row = db.execute("""
                    SELECT p.id AS playerId, c.id AS characterId
                    FROM accounts a JOIN players p ON p.id=a.playerId
                    JOIN characters c ON c.playerId=p.id WHERE a.username=?
                """, (username,)).fetchone()
            personas[rsn] = {
                "rsn": rsn,
                "team": team_name,
                "token": token,
                "playerId": row["playerId"],
                "characterId": row["characterId"],
                "captain": is_captain,
                "verifier": is_verifier,
                "admin": sys_role == "admin",
                "answer": role_answer,
            }

        # Timeline anchored relative to wall-clock UTC so Round 1 is settled and Round 2 is LIVE right now!
        wall_now = datetime.now(timezone.utc).replace(microsecond=0)
        t_create = wall_now - timedelta(days=5)
        t_closes = wall_now - timedelta(days=4, hours=2)
        t_start = wall_now - timedelta(days=4)         # 96h ago -> Round 1 = 0..72h, Round 2 = 72..144h (LIVE!)
        t_end = t_start + timedelta(days=14)
        fmt = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        admin_id = personas["Noir"]["playerId"]

        # Create competition at t_create via events/competition tables using the exact HTTP logic
        from fastapi.testclient import TestClient
        app = make_app(store, {}, test_packs=True)
        h_of = lambda rsn, ev=None: {
            "Authorization": "Bearer " + personas[rsn]["token"],
            **({"X-PvM-Event": ev} if ev else {}),
        }

        with TestClient(app, base_url="http://127.0.0.1") as client:
            with patch("backend.events.now", return_value=fmt(t_create)):
                ev = client.post("/api/v1/events", headers=h_of("Noir"), json={
                    "name": "Winter Clan League",
                    "dual": True,
                    "dailyTokens": 3,
                    "tokenCap": 12,
                    "refundHours": 72,
                    "closes": fmt(t_closes),
                    "start": fmt(t_start),
                    "end": fmt(t_end),
                    "questions": ["Preferred PvM role & bosses?"],
                }).raise_for_status().json()
                event_id = ev["id"]

                # Everyone registers & gets assigned to their clan team
                created_teams = set()
                for rsn, info in personas.items():
                    client.post(f"/api/v1/events/{event_id}/register", headers=h_of(rsn, event_id),
                                json={"answers": {"q1": info["answer"]}}).raise_for_status()
                    is_new_team = info["team"] not in created_teams
                    created_teams.add(info["team"])
                    client.post(f"/api/v1/competition/moves/{info['playerId']}", headers=h_of("Noir", event_id), json={
                        "fromTeam": None,
                        "toTeam": info["team"],
                        "create": is_new_team,
                        "version": 0,
                        "reason": "Initial clan draft",
                        "start": ev["start"],
                        "end": ev["end"],
                    }).raise_for_status()

            # Appoint captains and drop verifiers right after event start
            t_r1 = t_start + timedelta(hours=6)
            with patch("backend.events.now", return_value=fmt(t_r1)):
                for rsn, info in personas.items():
                    if info["captain"]:
                        client.post("/api/v1/league", headers=h_of("Noir", event_id), json={
                            "action": "role", "player": info["playerId"], "grant": True,
                        }).raise_for_status()
                    if info["verifier"] and not info["admin"]:
                        client.post(f"/api/v1/claims/role/{info['playerId']}", headers=h_of("Noir", event_id), json={
                            "grant": True, "reason": "Clan drop verifier",
                        }).raise_for_status()

                # Seed Round 1 drops across teams and open Round 1 personal packs
                r1_drops = [
                    # Nightfall Round 1: 4 Aces (Bronze/Steel) + matching triple of base-009 (custom Araxxi!) for Reforge + Dragon Zuk!
                    ("Noir", "tzkal-zuk", "Ek-ZekKil", ["base-209", "base-002", "base-003"], ["native"] * 3, 2),
                    ("Ash", "araxxor", "Spider leg top", ["base-001", "base-004", "base-053"], ["native"] * 3, 5),
                    ("Zez PvM", "araxxor", "Araxxi's fang", ["base-009", "base-009", "base-009"], ["native"] * 3, 9),
                    ("Ash", "kerapac", "Staff shaft", ["base-105", "base-163", "base-057"], ["native"] * 3, 14),
                    # Dawn Guard Round 1: Rune & Dragon Telos (base-223 custom!) cards for trading & poker
                    ("Ember", "telos", "Dormant SoS", ["base-223", "base-159", "base-054"], ["native"] * 3, 4),
                    ("Vela", "raksha", "Greater Ricochet", ["base-055", "base-056", "base-106"], ["native"] * 3, 11),
                    # Shadow Clan (LootGoblin99): suspicious pull that gets traded to Dawn Guard!
                    ("LootGoblin99", "zamorak", "Bow of the Last Guardian", ["base-211", "base-010", "base-011"], ["native"] * 3, 8),
                ]
                for idx, (rsn, boss, item, cards_out, paths_out, hour_offset) in enumerate(r1_drops):
                    ts = fmt(t_start + timedelta(hours=hour_offset))
                    drop = {
                        "source": "Showcase tracker",
                        "sourceId": f"showcase-r1-{idx}",
                        "characterId": personas[rsn]["characterId"],
                        "itemId": item,
                        "quantity": 1,
                        "encounter": boss,
                        "occurredAt": ts,
                        "receivedAt": ts,
                    }
                    with patch("backend.discovery.reward", return_value=(cards_out, paths_out)):
                        pack = store.accept(drop, evidence="showcase", rule="standard-v1", encounter_id=boss)
                    store.open_pack(personas[rsn]["playerId"], pack["id"])

                # Round 1: Nightfall submits a Four-of-a-Kind Aces (with Dragon Zuk!) + King kicker hand!
                nf_league = client.get("/api/v1/league", headers=h_of("Noir", event_id)).raise_for_status().json()
                want_r1 = ["base-209", "base-002", "base-003", "base-004", "base-057"]
                r1_ids = []
                for d_id in want_r1:
                    match = next(c["id"] for c in nf_league["cards"] if c["design"] == d_id and c["id"] not in r1_ids)
                    r1_ids.append(match)
                client.post("/api/v1/league", headers=h_of("Noir", event_id), json={
                    "action": "submit", "round": 1, "ids": r1_ids,
                }).raise_for_status()

                # LootGoblin99 trades their suspicious Dragon base-211 to Dawn Guard for base-054
                sg_league = client.get("/api/v1/league", headers=h_of("LootGoblin99", event_id)).raise_for_status().json()
                suspect_uid = next(c["id"] for c in sg_league["cards"] if c["design"] == "base-211")
                client.post("/api/v1/league", headers=h_of("LootGoblin99", event_id), json={
                    "action": "offer", "round": 1, "target": "Dawn Guard", "ids": [suspect_uid], "want": "base-054",
                }).raise_for_status()
                dg_league = client.get("/api/v1/league", headers=h_of("Ember", event_id)).raise_for_status().json()
                open_offer = dg_league["offers"][0]["id"]
                return_uid = next(c["id"] for c in dg_league["cards"] if c["design"] == "base-054")
                client.post("/api/v1/league", headers=h_of("Ember", event_id), json={
                    "action": "accept", "round": 1, "offer": open_offer, "ids": [return_uid],
                }).raise_for_status()

            # Settle Round 1 right after the 72h mark, and switch board to "positions"
            t_settle = t_start + timedelta(hours=73)
            with patch("backend.events.now", return_value=fmt(t_settle)):
                client.post("/api/v1/league", headers=h_of("Noir", event_id), json={
                    "action": "settle", "round": 2,
                }).raise_for_status()
                client.post("/api/v1/league", headers=h_of("Noir", event_id), json={
                    "action": "visibility", "round": 2, "mode": "positions", "breakdown": False,
                }).raise_for_status()

            # Round 2 (LIVE RIGHT NOW!):
            # 1) Unopened packs waiting in Noir's Packs inbox (including 4-card Amascut Spotlight + Sealed Prismatic Joker!)
            t_r2 = wall_now - timedelta(hours=2)
            with patch("backend.events.now", return_value=fmt(t_r2)):
                unopened_noir = [
                    ("amascut", "Devourer's Guard", ["base-009", "base-058", "base-110", "base-278"],
                     ["native", "native", "native", "joker"], 0),
                    ("tzkal-zuk", "Magma Tempest codex", ["base-006", "base-059", "base-163", "base-209"],
                     ["native", "native", "native", "native"], 20),
                    ("kerapac", "Fractured Staff piece", ["base-007", "base-008", "base-112"],
                     ["native", "native", "native"], 40),
                ]
                for idx, (boss, item, cards_out, paths_out, mins) in enumerate(unopened_noir):
                    ts = fmt(t_r2 + timedelta(minutes=mins))
                    drop = {
                        "source": "Manual verification",
                        "sourceId": f"showcase-r2-noir-{idx}",
                        "characterId": personas["Noir"]["characterId"],
                        "itemId": item,
                        "quantity": 1,
                        "encounter": boss,
                        "occurredAt": ts,
                        "receivedAt": ts,
                    }
                    with patch("backend.discovery.reward", return_value=(cards_out, paths_out)):
                        store.accept(drop, evidence="screenshot", rule="standard-v1", encounter_id=boss)

                # 2) Dawn Guard posts an open trade offer to Nightfall in Round 2 (offering Dragon Telos base-223 for Rune Kerapac base-163!)
                dg_r2 = client.get("/api/v1/league", headers=h_of("Ember", event_id)).raise_for_status().json()
                telos_uid = next(c["id"] for c in dg_r2["cards"] if c["design"] == "base-223")
                client.post("/api/v1/league", headers=h_of("Ember", event_id), json={
                    "action": "offer", "round": 2, "target": "Nightfall", "ids": [telos_uid], "want": "base-163",
                }).raise_for_status()

            # 3) Two pending drop claims with synthetic RS3 loot-beam screenshots in the Drops review queue!
            pending_claims = [
                ("Ash", "nex-angel-of-death", "Wand of the praesul",
                 "7-man clan AoD hour — chest #1!", "#f472b6", 15),
                ("Ember", "kerapac", "Fractured Staff of Armadyl piece",
                 "Solo HM trio split with Vela", "#38bdf8", 35),
            ]
            for idx, (rsn, boss, item, note, accent, mins) in enumerate(pending_claims):
                ts = fmt(t_r2 + timedelta(minutes=mins))
                png_bytes = _make_loot_screenshot(rsn, boss, item, ts, accent=accent)
                claim_json = json.dumps({
                    "id": f"{idx + 1:032x}",
                    "revision": 0,
                    "encounter": boss,
                    "item": item,
                    "quantity": 1,
                    "occurredAt": ts,
                    "notes": note,
                })
                upload = UploadFile(
                    file=io.BytesIO(png_bytes),
                    size=len(png_bytes),
                    filename=f"drop-{idx + 1}.png",
                    headers=Headers({"content-type": "image/png"}),
                )
                with store.connect() as rdb:
                    ev_obj = events.lookup(rdb, event_id)
                claims.save_upload(store, ev_obj, personas[rsn]["playerId"], claim_json, [upload])

        # Verify all 14 database + paired .teams invariants!
        verify_database(store.path)

        meta = {
            "eventId": event_id,
            "personas": [
                {"rsn": p["rsn"], "team": p["team"], "token": p["token"],
                 "role": ("Admin · Captain" if p["admin"] else "Verifier · Captain" if p["captain"] and p["verifier"]
                          else "Suspect Captain" if p["captain"] else "Verifier" if p["verifier"] else "Member")}
                for p in personas.values()
            ],
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return {"store": store, "meta": meta}
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)


SERVER_SWITCHER_WIDGET = r"""
<style>
  .pvmShowBar {
    position: fixed; right: 14px; bottom: 14px; z-index: 40;
    font: 12.5px/1.4 system-ui, sans-serif; color: #f5f0e5;
    transition: opacity .15s;
  }
  body:has(dialog[open]) .pvmShowBar { opacity: .18; pointer-events: none; }
  .pvmShowPill {
    background: linear-gradient(135deg, #1b1630, #0e1729);
    color: #fde68a; border: 1px solid #eab30899; border-radius: 999px;
    padding: 8px 14px; font-weight: 700; cursor: pointer;
    box-shadow: 0 8px 24px #000a;
  }
  .pvmShowCard {
    width: min(340px, calc(100vw - 28px));
    background: #0d1424f5; border: 1px solid #eab30888; border-radius: 14px;
    padding: 12px; box-shadow: 0 14px 36px #000c; backdrop-filter: blur(8px);
  }
  .pvmShowHead { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
  .pvmShowHead strong { color: #fde68a; font-size: 12.5px; letter-spacing: .04em; }
  .pvmShowMin {
    background: transparent; border: 1px solid #ffffff29; color: #cbd5e1;
    border-radius: 8px; padding: 2px 8px; cursor: pointer;
  }
  .pvmShowRow { display: grid; gap: 6px; margin-top: 8px; }
  .pvmShowRow select, .pvmShowRow button, .pvmShowLinks a {
    background: #162036; color: #f1f5f9; border: 1px solid #334155;
    border-radius: 8px; padding: 6px 9px; font-size: 12.5px; text-decoration: none;
  }
  .pvmShowRow button:hover, .pvmShowLinks a:hover { background: #1e2b48; border-color: #eab308aa; cursor: pointer; }
  .pvmShowLinks { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 6px; }
  .pvmShowLinks a { text-align: center; color: #fde68a; font-weight: 600; }
  .pvmShowHint { margin: 4px 0 0; font-size: 11.5px; color: #94a3b8; }
</style>
<aside class="pvmShowBar" aria-label="Local showcase controls">
  <button type="button" class="pvmShowPill" id="pvmShowOpen" hidden>✦ Showcase Switcher</button>
  <div class="pvmShowCard" id="pvmShowCard">
    <div class="pvmShowHead">
      <strong>✦ LOCAL CLAN SHOWCASE</strong>
      <button type="button" class="pvmShowMin" id="pvmShowMin">Minimize</button>
    </div>
    <p class="pvmShowHint">Switch accounts instantly or test admin/verifier/league flows:</p>
    <div class="pvmShowRow">
      <select id="pvmPersonaSelect" aria-label="Active showcase character"></select>
      <button type="button" id="pvmResetDb">↺ Reset seeded showcase database</button>
    </div>
    <div class="pvmShowLinks">
      <a href="/studio/" target="_blank" rel="noopener">✦ Card Studio</a>
      <a href="/showcase.html" download="pvm-tcg-showcase.html">⬇ Discord HTML</a>
    </div>
  </div>
</aside>
<script type="module">
  import { $, loadCatalogue, refresh, resetState, run, state, status } from '/participant/navigation.js';
  const meta = window.__PVM_SHOWCASE__;
  const savedRsn = sessionStorage.getItem('pvm-showcase-rsn');
  const active = meta.personas.find(p => p.rsn === savedRsn) || meta.personas[0];

  const sel = $('pvmPersonaSelect');
  sel.innerHTML = meta.personas.map(p =>
    `<option value="${p.rsn}" ${p.rsn === active.rsn ? 'selected' : ''}>${p.rsn} · ${p.team} (${p.role})</option>`
  ).join('');

  $('pvmShowMin').onclick = () => { $('pvmShowCard').hidden = true; $('pvmShowOpen').hidden = false; };
  $('pvmShowOpen').onclick = () => { $('pvmShowOpen').hidden = true; $('pvmShowCard').hidden = false; };

  async function switchPersona(persona, announce = false) {
    sessionStorage.setItem('pvm-showcase-rsn', persona.rsn);
    if ($('emporium')) $('emporium').close();
    if ($('modal').open) $('modal').close();
    clearInterval(state.hiscoreTimer);
    resetState({ token: persona.token, selectedEvent: meta.eventId, section: state.section || 'packs' });
    await loadCatalogue();
    await refresh();
    if (announce) status(`Switched to ${persona.rsn} (${persona.team} · ${persona.role})`);
  }

  // Wait one microtask for site.js's initial login() render, then sign in automatically.
  queueMicrotask(() => run(() => switchPersona(active, false)));

  sel.onchange = () => {
    const next = meta.personas.find(p => p.rsn === sel.value);
    if (next) run(() => switchPersona(next, true));
  };

  $('pvmResetDb').onclick = () => {
    if (!confirm('Reset the local showcase database back to its initial Round 2 state?')) return;
    run(async () => {
      const res = await fetch('/api/v1/showcase/reset', {
        method: 'POST',
        headers: { 'X-PvM-Showcase': 'reset' }
      });
      if (!res.ok) throw new Error('Reset failed');
      const updated = await res.json();
      window.__PVM_SHOWCASE__ = updated;
      const next = updated.personas.find(p => p.rsn === sel.value) || updated.personas[0];
      sel.innerHTML = updated.personas.map(p =>
        `<option value="${p.rsn}" ${p.rsn === next.rsn ? 'selected' : ''}>${p.rsn} · ${p.team} (${p.role})</option>`
      ).join('');
      await switchPersona(next, false);
      status('Showcase database freshly re-seeded!');
    });
  };
</script>
"""


def make_showcase_app(db_path: Path, *, reset: bool = False):
    state_holder = seed_showcase(db_path, reset=reset)
    inner = make_app(state_holder["store"], {}, test_packs=True)

    # Override "/" to inject the instant persona switcher for loopback showcase mode,
    # and serve "/showcase.html" as the downloadable single-file Discord HTML bundle.
    existing_routes = [r for r in inner.router.routes if getattr(r, "path", None) != "/"]
    inner.router.routes = []

    @inner.get("/")
    def showcase_root():
        html = (ROOT / "participant/index.html").read_text(encoding="utf-8")
        html = html.replace('data-mode="demo"', 'data-mode="server" data-test-packs="enabled"')
        boot = f"<script>window.__PVM_SHOWCASE__ = {json.dumps(state_holder['meta'])};</script>\n{SERVER_SWITCHER_WIDGET}"
        html = html.replace("</body>", boot + "\n</body>")
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @inner.get("/showcase.html")
    def downloadable_html():
        return HTMLResponse(
            build_offline_html(),
            headers={"Cache-Control": "no-store"},
        )

    @inner.post("/api/v1/showcase/reset")
    def reset_showcase(request: Request):
        if request.headers.get("X-PvM-Showcase") != "reset":
            raise HTTPException(403, "Missing showcase header")
        rebuilt = seed_showcase(db_path, reset=True)
        state_holder["meta"] = rebuilt["meta"]
        return JSONResponse(rebuilt["meta"], headers={"Cache-Control": "no-store"})

    inner.router.routes.extend(existing_routes)
    return inner


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")

    exp = sub.add_parser("export", help="Build a single-file offline HTML demo to drop in Discord")
    exp.add_argument("--out", type=Path, default=ROOT / "dist/pvm-tcg-showcase.html")

    srv = sub.add_parser("serve", help="Run the seeded local showcase server on 127.0.0.1")
    srv.add_argument("--db", type=Path, default=Path.home() / ".pvm-tcg/showcase.sqlite")
    srv.add_argument("--port", type=int, default=8001)
    srv.add_argument("--reset", action="store_true", help="Reset and re-seed the showcase database on startup")
    srv.add_argument("--export-html", type=Path, default=ROOT / "dist/pvm-tcg-showcase.html",
                     help="Also build the standalone Discord HTML file on startup")

    args = parser.parse_args()
    cmd = args.command or "serve"
    if cmd == "export":
        out = export_offline_html(args.out)
        print(f"Built standalone offline showcase ({out.stat().st_size // 1024} KB): {out}")
        return

    out = export_offline_html(args.export_html)
    print(f"Built standalone Discord HTML ({out.stat().st_size // 1024} KB): {out}", flush=True)
    app = make_showcase_app(args.db, reset=args.reset)
    print(f"Showcase server ready at http://127.0.0.1:{args.port}/ (offline file also at /showcase.html)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
