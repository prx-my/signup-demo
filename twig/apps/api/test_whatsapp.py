"""WhatsApp: Meta's verify check, signatures, parsing, replies, the 24-hour fallback, linking by code."""

import hashlib
import hmac
import json

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

import channels
import conversation
from channels import whatsapp
from db import DB

SECRET = "app-secret"
PHONE = "919999999999"
CONNECT = "https://twig.example.com/connect"


def fake_user(request: Request) -> dict:
    email = request.headers.get("x-test-user")
    if not email:
        raise HTTPException(401)
    return {"email": email}


@pytest.fixture
def db(tmp_path):
    return DB(tmp_path / "app.db")


@pytest.fixture
def client(monkeypatch, db):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "verify-me")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123")
    monkeypatch.setenv("WHATSAPP_TEMPLATE_UPDATE", "twigs_update")
    whatsapp._seen.clear()
    whatsapp._number.clear()
    app = FastAPI()
    app.include_router(whatsapp.build_router(db, fake_user, CONNECT))
    return TestClient(app)


@pytest.fixture
def sent(monkeypatch):
    """Capture outgoing Graph API messages instead of hitting Meta."""
    calls = []

    def graph(request):
        if request.method == "GET":  # the bot's own number
            return httpx.Response(200, json={"display_phone_number": "+91 81784 65273"})
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"messages": [{"id": "wamid.out"}]})

    monkeypatch.setattr(channels, "http", httpx.AsyncClient(transport=httpx.MockTransport(graph)))
    return calls


def post(client, payload, secret=SECRET):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/api/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": sig})


def inbound(message=None, status=None):
    value = {"messages": [message]} if message else {"statuses": [status]}
    return {"entry": [{"changes": [{"value": value}]}]}


n = 0


def text(body, phone=PHONE):
    global n
    n += 1
    return inbound({"from": phone, "id": f"wamid.{n}", "type": "text", "text": {"body": body}})


def link(client, sent, email="a@example.com", phone=PHONE):
    code = client.post("/api/whatsapp/link", headers={"x-test-user": email}).json()["code"]
    post(client, text(f"link {code}", phone))
    sent.clear()
    return code


def test_verify_challenge(client):
    q = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"}
    assert client.get("/api/webhooks/whatsapp", params=q).text == "42"
    assert client.get("/api/webhooks/whatsapp", params={**q, "hub.verify_token": "nope"}).status_code == 403


def test_rejects_bad_or_missing_signature(client, monkeypatch):
    assert post(client, text("hi"), secret="wrong").status_code == 401
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "")
    assert post(client, text("hi")).status_code == 401  # fails closed when unconfigured


def test_linked_text_reaches_handler_once_and_gets_reply(client, sent):
    link(client, sent)
    msg = text("test the button")
    assert post(client, msg).status_code == 200
    assert post(client, msg).status_code == 200  # Meta retry, same id
    assert len(sent) == 1
    reply = sent[0]
    assert reply["to"] == PHONE
    assert reply["interactive"]["body"]["text"] == "Twigs got: test the button"
    assert [b["reply"]["id"] for b in reply["interactive"]["action"]["buttons"]] == ["approve", "reject"]


def test_button_tap_is_parsed(client, monkeypatch):
    got = []

    async def fake(db, msg, connect_url):
        got.append(msg)

    monkeypatch.setattr(conversation, "handle", fake)
    tap = {"from": PHONE, "id": "wamid.tap", "type": "interactive",
           "interactive": {"type": "button_reply", "button_reply": {"id": "approve", "title": "Approve"}}}
    post(client, inbound(tap))
    assert got[0].button == "approve" and got[0].text == "Approve"


def test_closed_window_sends_template(client, sent):
    status = {"id": "wamid.out", "status": "failed", "recipient_id": PHONE, "errors": [{"code": 131047}]}
    post(client, inbound(status=status))
    assert sent == [{"messaging_product": "whatsapp", "to": PHONE, "type": "template",
                     "template": {"name": "twigs_update", "language": {"code": "en"}}}]


def test_delivery_statuses_are_ignored(client, sent):
    post(client, inbound(status={"id": "wamid.out", "status": "delivered", "recipient_id": PHONE}))
    assert sent == []


# linking

def test_unlinked_number_is_told_how_to_link(client, sent):
    post(client, text("make the button green"))
    assert sent[0]["text"]["body"] == f"Hi! To use Twigs here, open {CONNECT} and tap Connect WhatsApp."


def test_link_by_code(client, sent, db):
    me = {"x-test-user": "a@example.com"}
    assert client.get("/api/whatsapp", headers=me).json()["connected"] is False
    got = client.post("/api/whatsapp/link", headers=me).json()
    assert got["minutes"] == 10 and got["number"] == "+918178465273"
    assert got["open_url"] == f"https://wa.me/918178465273?text={got['code']}"

    post(client, text(f"please link {got['code'].lower()}"))  # "PLEASE" looks like a code too
    assert sent[-1]["text"]["body"].startswith("Linked to a@example.com")
    status = client.get("/api/whatsapp", headers=me).json()
    assert status["connected"] is True and status["phone"] == "+91 •••• 9999"

    assert db.claim_link_code(got["code"], "whatsapp", "910000000000") is None  # single use


def test_expired_code_does_not_link(client, sent, db):
    db.add_link_code("a@example.com", "ABCDEF", 0)
    post(client, text("ABCDEF"))
    assert db.chat_user("whatsapp", PHONE) is None
    assert sent[-1]["text"]["body"].startswith("Hi! To use Twigs here")


def test_new_number_replaces_old_one_and_disconnect(client, sent, db):
    link(client, sent, phone="911111111111")
    link(client, sent, phone="912222222222")
    assert db.chat_user("whatsapp", "911111111111") is None
    assert db.chat_user("whatsapp", "912222222222") == "a@example.com"
    client.post("/api/whatsapp/disconnect", headers={"x-test-user": "a@example.com"})
    assert db.chat_user("whatsapp", "912222222222") is None


def test_account_endpoints_need_sign_in(client):
    assert client.get("/api/whatsapp").status_code == 401
    assert client.post("/api/whatsapp/link").status_code == 401
