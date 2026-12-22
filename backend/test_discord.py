import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.discord_login import Discord
from backend.local import make_app, seed


class DiscordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "discord.sqlite")
        seed(self.store)
        config = Discord("123", secrets.token_hex(16), "http://localhost/api/v1/discord/callback")
        self.app = make_app(self.store, {}, discord=config)
        self.client = TestClient(self.app, base_url="http://localhost/api/v1/")

    def start(self, headers=None):
        response = self.client.post("discord/link" if headers else "discord/start", headers=headers or {})
        self.assertEqual(response.status_code, 200, response.text)
        params = parse_qs(urlparse(response.json()["url"]).query)
        self.assertEqual(params["scope"], ["identify"])
        return params["state"][0]

    def callback(self, state, identity="1234567890", client=None):
        with patch.object(Discord, "identity", return_value=identity):
            return (client or self.client).get("discord/callback", params={"state":state,"code":"code"},
                                              follow_redirects=False)

    def complete(self, state, identity="1234567890"):
        result = self.callback(state, identity)
        self.assertEqual(result.status_code, 303)
        self.assertEqual(result.headers["location"], "/?discord=finish")
        response = self.client.post("discord/finish", headers={"X-PvM-Login":"discord"})
        self.assertEqual(response.status_code, 200)
        return {"Authorization":"Bearer "+response.json()["token"]}

    def test_one_account_distinct_sessions_and_replay_protection(self):
        state = self.start()
        other = TestClient(self.app, base_url="http://localhost/api/v1/")
        self.assertEqual(self.callback(state, client=other).headers["location"], "/?discord=failed")
        first = self.complete(state)
        self.assertEqual(self.callback(state).headers["location"], "/?discord=failed")
        self.assertEqual(self.client.post("discord/finish", headers={"X-PvM-Login":"discord"}).status_code, 401)
        second = self.complete(self.start())
        self.assertNotEqual(first, second)
        self.assertEqual(self.client.get("me", headers=first).json(), self.client.get("me", headers=second).json())
        self.assertEqual(self.client.get("packs", headers=second).status_code, 403)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM discord_identities").fetchone()[0], 1)

    def test_existing_link_collision_and_expiry(self):
        def register(name):
            r = self.client.post("register",json=dict(username=name,password=secrets.token_hex(16)))
            return {"Authorization":"Bearer "+r.json()["token"]}
        local = register("Original")
        self.complete(self.start(local))
        returned = self.complete(self.start())
        self.assertEqual(self.client.get("me", headers=returned).json()["username"], "Original")
        self.assertEqual(self.callback(self.start(register("Different"))).headers["location"], "/?discord=failed")
        state = self.start()
        with patch("backend.discord_login.time", return_value=10**10):
            self.assertEqual(self.callback(state).headers["location"], "/?discord=failed")

    def test_token_exchange_and_minimal_identity(self):
        import httpx
        from urllib.parse import parse_qs
        from backend.discord_login import API
        config = Discord("123",secrets.token_hex(16),"http://localhost/api/v1/discord/callback")
        def respond(request):
            if request.url.path.endswith("/token"):
                self.assertEqual(str(request.url),API+"/oauth2/token")
                self.assertTrue(request.headers["Authorization"].startswith("Basic "))
                form = parse_qs(request.content.decode())
                self.assertEqual(form["redirect_uri"],[config.redirect])
                self.assertEqual(form["code_verifier"],["verifier"])
                return httpx.Response(200,json={"access_token":"synthetic"})
            self.assertEqual(str(request.url),API+"/users/@me")
            self.assertEqual(request.headers["Authorization"],"Bearer synthetic")
            return httpx.Response(200,json={"id":"56789","username":"untrusted"})
        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch("backend.discord_login.httpx.Client",return_value=client):
            self.assertEqual(config.identity("test","verifier"),"56789")

    def test_disable_and_logout_during_link(self):
        off = TestClient(make_app(self.store, {}), base_url="http://localhost")
        self.assertEqual(off.post("/api/v1/discord/start").status_code,404)
        register = self.client.post("register",json=dict(username="Before",password=secrets.token_hex(16)))
        headers = {"Authorization":"Bearer "+register.json()["token"]}
        state = self.start(headers)
        self.client.post("logout",headers=headers)
        self.assertEqual(self.callback(state).headers["location"],"/?discord=failed")

    def test_remember_cookie_expiry_logout_and_origin(self):
        headers={"X-PvM-Login":"discord"}
        def remember():
            url=self.client.post("discord/start?remember=true").json()["url"]
            self.callback(parse_qs(urlparse(url).query)["state"][0])
            r=self.client.post("discord/finish",headers=headers)
            self.assertEqual(r.json(),{"remembered":True,"expiresIn":1209600})
            cookie=next(v for v in r.headers.get_list("set-cookie") if v.startswith("pvm_remember="))
            for flag in ("HttpOnly","SameSite=strict","Max-Age=1209600","Path=/api/v1"):
                self.assertIn(flag,cookie)
            return self.client.cookies["pvm_remember"]
        token=remember()
        self.assertEqual(self.client.get("me",headers=headers).status_code,200)
        self.assertEqual(self.client.get("me").status_code,401)
        self.assertEqual(self.client.post("logout",headers=dict(headers,Origin="https://invalid.example")).status_code,401)
        with patch("backend.accounts.time",return_value=10**10):
            self.assertEqual(self.client.get("me",headers=headers).status_code,401)
        self.assertEqual(self.client.post("logout",headers=headers).status_code,204)
        self.assertNotIn("pvm_remember",self.client.cookies)
        self.assertEqual(self.client.get("me",headers={"Authorization":"Bearer "+token}).status_code,401)
        self.complete(self.start())
        self.assertNotIn("pvm_remember",self.client.cookies)
