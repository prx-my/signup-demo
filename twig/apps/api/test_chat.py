"""How opencode messages become chat messages (shapes captured from opencode v2.3.0)."""

from chat import to_message


def test_user_message():
    assert to_message({"id": "m1", "type": "user", "text": "hi"}) == {"id": "m1", "who": "you", "text": "hi"}


def test_assistant_text_and_tools():
    m = to_message({
        "id": "m2",
        "type": "assistant",
        "content": [
            {"type": "reasoning", "text": "thinking"},
            {"type": "text", "text": "I'll read it."},
            {"type": "tool", "name": "read", "state": {"status": "completed", "input": {"path": "C:\\w\\.workspaces\\demo\\app\\page.tsx"}}},
            {"type": "tool", "name": "bash", "state": {"status": "running", "input": {"command": "pnpm build"}}},
        ],
    })
    assert m["who"] == "bot"
    assert m["text"] == "I'll read it."  # reasoning is not shown
    assert m["tools"] == [
        {"name": "read", "status": "completed", "target": "C:\\w\\.workspaces\\demo\\app\\page.tsx"},
        {"name": "bash", "status": "running", "target": "pnpm build"},
    ]


def test_idle_and_empty_messages_are_dropped():
    assert to_message({"id": "m3", "type": "idle", "outcome": "succeeded"}) is None
    assert to_message({"id": "m4", "type": "assistant", "content": [{"type": "reasoning", "text": "x"}]}) is None


def test_our_tools_become_cards():
    m = to_message({
        "id": "m5",
        "type": "assistant",
        "content": [
            {"type": "text", "text": "Here it is."},
            {"type": "tool", "name": "laughing-engine_show_preview", "state": {
                "status": "completed",
                "content": [{"type": "text", "text": '{"kind": "preview", "n": 1, "path": "/", "shots": {}}'}],
            }},
            {"type": "tool", "name": "read", "state": {"status": "completed", "input": {"path": "a.txt"}}},
        ],
    })
    assert m["cards"] == [{"kind": "preview", "status": "completed", "n": 1, "path": "/", "shots": {}}]
    assert [t["name"] for t in m["tools"]] == ["read"]  # our tools aren't listed as plain steps


def test_a_running_tool_is_a_pending_card():
    m = to_message({"id": "m6", "type": "assistant", "content": [
        {"type": "tool", "name": "laughing-engine_publish", "state": {"status": "running"}},
    ]})
    assert m["cards"] == [{"kind": "live", "status": "running"}]
