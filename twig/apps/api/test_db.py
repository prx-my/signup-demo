"""Chats in SQLite."""

from db import DB


def test_chat_updates(tmp_path):
    db = DB(tmp_path / "app.db")
    db.add_project("p", "P", "https://github.com/o/p.git", "dir", "seed")
    db.add_chat(id="abcd1234", project="p", user_email="me@x", session_id="s", branch="le/abcd1234", directory="d")
    db.update_chat("abcd1234")  # just a bump (was a SQL error)
    db.update_chat("abcd1234", title="Shorter form", status="published")
    chat = db.chat("abcd1234")
    assert (chat["title"], chat["status"]) == ("Shorter form", "published")
    assert db.next_preview("abcd1234") == 1 and db.next_preview("abcd1234") == 2
    assert [c["id"] for c in db.chats("p", "me@x")] == ["abcd1234"]
    assert db.chats("p", "someone@else") == []
