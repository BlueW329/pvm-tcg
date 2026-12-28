"""Export only synthetic fixtures from a fresh, private server instance."""
import base64
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from PIL import Image

from backend.showcase import ROSTER, Collection, make_app, seed


def webp(raw):
    output = BytesIO()
    with Image.open(BytesIO(raw)) as image:
        image.save(output, "WEBP", quality=90)
    return "data:image/webp;base64," + base64.b64encode(output.getvalue()).decode()


def fixtures():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        store = Collection(root / "demo.sqlite")
        app = make_app(store, {})
        tokens = seed(store, app, root)
        with TestClient(app, base_url="http://127.0.0.1/api/v1/") as client:
            def request(person, path, body=None, binary=False):
                headers = {"Authorization": "Bearer " + tokens[person]}
                response = (client.get(path, headers=headers) if body is None else
                            client.post(path, headers=headers, json=body or None)).raise_for_status()
                return response.content if binary else response.json()

            event = request("Noir", "events")["events"][0]
            client.headers["X-PvM-Event"] = event["id"]
            league = request("Noir", "league")
            listing = request("Mimi", "claims?view=history")
            claims, images = [], {}
            for row in listing["items"]:
                key = row["id"]
                claim = request("Mimi", "claims/detail/" + key)
                claim["boss"] = row["boss"]
                claims.append(claim)
                for image in claim["images"]:
                    path = f'claims/image/{key}/{image["id"]}?original=true'
                    raw = request("Mimi", path, binary=True)
                    images[image["id"]] = "data:image/png;base64," + base64.b64encode(raw).decode()
                # Precompute both awards. The browser withholds them until approval.
                if claim["status"] == "pending":
                    result = request("Mimi", f"claims/{key}/review", dict(action="approve", revision=1))
                    claim["packId"] = result["packId"]

            request("Mimi", f'events/{event["id"]}/release-jokers', dict(reason="Export synthetic faces"))
            packs, personal, shared = [], {}, {}
            with store.connect() as db:
                links = dict(db.execute("SELECT teamPack,personal FROM paired_awards"))
            for name, (team, role) in ROSTER.items():
                for pack in request(name, "packs"):
                    request(name, "packs/" + pack["id"] + "/open", {})
                    packs.append(pack)
                personal[name] = request(name, "binder")["copies"]
            for name, (team, role) in ROSTER.items():
                if role == "Captain":
                    shared[team] = request(name, "team/binder")["copies"]
                    for copy in shared[team]:
                        copy["personalPack"] = links[copy["packId"]]
            assets = {}
            client.base_url = "http://127.0.0.1/"
            catalogue = request("Noir", "/data/base-set.json")
            for key, card in catalogue["designs"].items():
                if card.get("installed"):
                    assets[key] = {face:webp(request("Noir", f"/data/designs/{key}/{face}", binary=True))
                                   for face in ("front", "thumb", "back")}
            return dict(roster=ROSTER, event=event, claims=claims, images=images, assets=assets,
                        bosses=listing["bosses"], packs=packs, personal=personal, shared=shared,
                        finishes=catalogue["finishes"], rules=league["rules"], history=league["history"],
                        recipes=league["recipes"], visibility=league["visibility"])
