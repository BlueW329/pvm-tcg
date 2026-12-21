import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.accounts import approve, verified_character
from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed


class AccountTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "accounts.sqlite")
        seed(self.store)
        self.client = TestClient(make_app(self.store, {}), base_url="http://localhost/api/v1/")
        self.credentials = {"username": "Collector", "password": secrets.token_hex(16)}

    def register(self, username="Collector"):
        body = dict(self.credentials, username=username)
        result = self.client.post("register", json=body)
        self.assertEqual(result.status_code, 201)
        return {"Authorization": "Bearer " + result.json()["token"]}

    def claim(self, headers):
        return self.client.post("character", headers=headers, json={"name": "Test Hero"})

    def test_account_lifecycle(self):
        h = self.register()
        self.assertEqual(self.client.post("register", json=dict(self.credentials, username="collector")).status_code, 409)
        self.assertEqual(self.client.get("packs", headers=h).status_code, 403)
        code = self.claim(h).json()["code"]
        with self.assertRaises(ValueError):
            approve(self.store, "Collector", "Other", code, "test-team")
        with self.assertRaises(ValueError):
            verified_character(self.store, "Test Hero")
        approve(self.store, "Collector", "test_hero", code, "test-team")
        with self.assertRaises(ValueError):
            approve(self.store, "Collector", "Test Hero", code, "test-team")
        self.assertEqual(self.client.get("me", headers=h).json()["character"], "Test Hero")
        self.assertEqual(self.claim(self.register("Second")).status_code, 409)
        character = verified_character(self.store, "Test Hero")
        pack = record_drop(self.store, dict(FIXTURE["drop"], characterId=character))
        self.assertEqual(self.client.get("packs", headers=h).json(), [pack])
        self.assertEqual(self.client.post("logout", headers=h).status_code, 204)
        self.assertEqual(self.client.get("me", headers=h).status_code, 401)
        self.assertEqual(self.client.post("login", json=dict(self.credentials, password="wrong")).status_code, 401)
        token = self.client.post("login", json=self.credentials).json()["token"]
        h = {"Authorization": "Bearer " + token}
        self.assertEqual(self.client.get("packs", headers=h).json(), [pack])
        with patch("backend.accounts.time", return_value=10**10):
            self.assertEqual(self.client.get("me", headers=h).status_code, 401)

    def test_expiry_retry_and_limits(self):
        h = self.register()
        code = self.claim(h).json()["code"]
        with patch("backend.accounts.time", return_value=10**10), self.assertRaises(ValueError):
            approve(self.store, "Collector", "Test Hero", code, "test-team")
        for _ in range(12):
            response = self.client.post("login", json=dict(self.credentials, password="wrong"))
        self.assertEqual(response.status_code, 429)
        self.assertNotIn(self.credentials["password"], self.client.post("register", json=dict(self.credentials, extra=1)).text)
