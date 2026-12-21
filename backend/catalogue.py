"""Static catalogue, operator lookups and shared neutral Studio assets."""
import base64
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "data/base-set.json"


def sync(db):
    data = json.loads(BASE.read_text(encoding="utf-8"))
    names = data["encounters"]
    db.executemany("""INSERT INTO encounters VALUES(?,?)
                      ON CONFLICT(encounter_id) DO UPDATE SET name=excluded.name
                      WHERE name<>excluded.name""", names.items())
    if len(data["designs"]) != 280:
        raise ValueError("Incomplete base set")
    for key, d in data["designs"].items():
        links = d["encounter_ids"]
        title = d.get("title", names[links[0]])
        tier = d["material"]
        kind = "joker" if tier == "Prismatic" else "standard"
        db.execute("""
            INSERT INTO card_designs VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(design_id) DO UPDATE SET title=excluded.title,rank=excluded.rank,
                suit=excluded.suit,art=excluded.art,frame=excluded.frame,
                flavour=CASE WHEN EXISTS (SELECT 1 FROM design_assets WHERE design_id=excluded.design_id)
                         THEN card_designs.flavour ELSE excluded.flavour END
        """, (key, d["number"], d["slot"], tier, d.get("frame", tier), title,
              d["rank"], d["suit"], kind, d["art"], d["flavour"]))
        old = {r[0] for r in db.execute("SELECT encounter_id FROM design_encounters WHERE design_id=?", (key,))}
        if old and old != set(links):
            raise ValueError(f"Encounter identity changed for {key}")
        if not old:
            db.executemany("INSERT INTO design_encounters VALUES(?,?)", [(key, e) for e in links])


def migrate(db):
    sync(db)
    db.execute("""INSERT INTO card_copies SELECT c.id,c.designId,p.playerId,p.openedAt,c.packId,c.slot
                  FROM copies c JOIN packs p ON p.id=c.packId""")
    db.execute("DROP TABLE copies")
    db.execute("DROP TABLE designs")
    # All historical fixture drops came from the single Zuk adapter.
    db.execute("UPDATE drops SET encounter_id='tzkal-zuk' WHERE source='fixture'")


def resolve(db, number, material):
    row = db.execute("""SELECT * FROM card_designs WHERE material=? COLLATE NOCASE
                        AND (slot=? OR number=?)""", (material.strip(), number, number)).fetchone()
    if not row:
        raise ValueError("Use a deck slot or matching set number and a material tier")
    return row


def map_item(store, item, number, material):
    if not re.fullmatch(r"[1-9][0-9]*", item):
        raise ValueError("Expected a positive item ID")
    with store.connect(write=True) as db:
        design = resolve(db, number, material)
        db.execute("""INSERT INTO item_designs VALUES(?,?)
                      ON CONFLICT(item_id) DO UPDATE SET design_id=excluded.design_id""",
                   (item, design["design_id"]))
        return design["design_id"]


def install(store, path):
    if path.stat().st_size > 8_000_000:
        raise ValueError("Asset exceeds 8 MB")
    asset = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(asset, dict) or asset.get("format") != "pvm-design-1":
        raise ValueError("Use Export design in the Studio")
    fields = asset.get("fields")
    if not isinstance(fields, dict) or any(k in fields for k in ("collector","timestamp","event","source")):
        raise ValueError("Expected neutral fields")
    if asset.get("layout") not in ("window", "bleed") or not isinstance(asset.get("designId"), str):
        raise ValueError("Invalid layout or identity")
    for key in ("front", "thumb", "back"):
        if not re.fullmatch(r"data:image/(?:webp|png|jpeg);base64,[A-Za-z0-9+/=]+", str(asset.get(key))):
            raise ValueError("Invalid design image")
        base64.b64decode(asset[key].split(",")[1], validate=True)
    with store.connect(write=True) as db:
        design = db.execute("SELECT * FROM card_designs WHERE design_id=?", (asset.get("designId"),)).fetchone()
        if (not design or str(fields.get("number")).split("/")[0] != str(design["number"])
                or any(fields.get(k) != design[k] for k in ("rank", "suit"))
                or asset.get("frame") != design["frame"]):
            raise ValueError("Design ID, rank, suit or frame does not match the catalogue")
        db.execute("UPDATE card_designs SET flavour=? WHERE design_id=?",
                   (str(fields.get("flavour") or ""), design["design_id"]))
        db.execute("""INSERT INTO design_assets VALUES(?,?) ON CONFLICT(design_id)
                      DO UPDATE SET asset=excluded.asset""", (design["design_id"], json.dumps(asset)))
        return design["design_id"]
