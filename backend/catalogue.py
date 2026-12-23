"""Static catalogue, operator lookups and shared neutral Studio assets."""
import base64
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

BASE = Path(__file__).resolve().parents[1] / "data/base-set.json"
_MEDIA_EXT = {"image/webp": "webp", "image/png": "png", "image/jpeg": "jpeg"}
_SAFE_ASSET_FILE = re.compile(r"^[0-9a-f]{64}\.(?:webp|png|jpeg)$")


def assets_path(db_path):
    return Path(str(db_path) + ".assets")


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


def _write_blob(directory, raw, ext):
    digest = hashlib.sha256(raw).hexdigest()
    filename = f"{digest}.{ext}"
    target = directory / filename
    if not target.is_file():
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            try:
                tmp.write(raw)
                tmp.close()
                os.chmod(tmp.name, 0o600)
                os.replace(tmp.name, target)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
    return filename, digest


def referenced_files(db):
    files = set()
    for (raw,) in db.execute("SELECT asset FROM design_assets"):
        meta = json.loads(raw)
        if meta.get("storage") == "disk-v1":
            for info in (meta.get("faces") or {}).values():
                fname = info.get("file", "")
                if not _SAFE_ASSET_FILE.fullmatch(fname):
                    raise ValueError("Invalid design asset path")
                files.add(fname)
    return files


def read_face(db_path, asset_raw, face):
    meta = json.loads(asset_raw)
    if meta.get("storage") == "disk-v1":
        info = (meta.get("faces") or {}).get(face)
        if not info or not _SAFE_ASSET_FILE.fullmatch(info.get("file", "")):
            raise LookupError("Missing design face")
        target = assets_path(db_path) / info["file"]
        if not target.is_file():
            raise LookupError("Missing design file")
        return target.read_bytes(), info["media"], info["sha256"]
    encoded_uri = meta.get(face)
    if not encoded_uri:
        raise LookupError("Missing design face")
    header, encoded = encoded_uri.split(",", 1)
    raw = base64.b64decode(encoded)
    return raw, header[5:].split(";")[0], hashlib.sha256(raw).hexdigest()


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
    decoded = {}
    for key in ("front", "thumb", "back"):
        uri = str(asset.get(key))
        if not re.fullmatch(r"data:image/(?:webp|png|jpeg);base64,[A-Za-z0-9+/=]+", uri):
            raise ValueError("Invalid design image")
        header, payload = uri.split(",", 1)
        media = header[5:].split(";")[0]
        decoded[key] = (base64.b64decode(payload, validate=True), media)
    with store.connect(write=True) as db:
        design = db.execute("SELECT * FROM card_designs WHERE design_id=?", (asset.get("designId"),)).fetchone()
        if (not design or str(fields.get("number")).split("/")[0] != str(design["number"])
                or any(fields.get(k) != design[k] for k in ("rank", "suit"))
                or asset.get("frame") != design["frame"]):
            raise ValueError("Design ID, rank, suit or frame does not match the catalogue")
        directory = assets_path(store.path)
        faces = {}
        for key, (raw, media) in decoded.items():
            filename, digest = _write_blob(directory, raw, _MEDIA_EXT[media])
            faces[key] = dict(file=filename, media=media, sha256=digest)
        manifest = dict(
            format="pvm-design-1",
            storage="disk-v1",
            designId=design["design_id"],
            frame=asset["frame"],
            layout=asset["layout"],
            fields=fields,
            faces=faces,
        )
        db.execute("UPDATE card_designs SET flavour=? WHERE design_id=?",
                   (str(fields.get("flavour") or ""), design["design_id"]))
        db.execute("""INSERT INTO design_assets VALUES(?,?) ON CONFLICT(design_id)
                      DO UPDATE SET asset=excluded.asset""", (design["design_id"], json.dumps(manifest)))
        return design["design_id"]
