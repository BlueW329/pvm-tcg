"""Simulated provider only. Exercise the actual state, cookies, callback and session."""
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit

from backend.discord_login import Discord


def provider():
    return Discord("123","synthetic","http://localhost/api/v1/discord/callback")


def signin(client,uid):
    url=client.post("discord/start").json()["url"]
    state=parse_qs(urlsplit(url).query)["state"][0]
    with patch.object(Discord,"identity",return_value=str(uid)):
        client.get("discord/callback",params={"state":state,"code":"test"},follow_redirects=False)
    token=client.post("discord/finish",headers={"X-PvM-Login":"discord"}).json()["token"]
    return {"Authorization":"Bearer "+token}
