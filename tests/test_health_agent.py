"""健康管理 Agent 端到端测试：SQLite 临时库 + 假模型，不依赖外部服务。"""

import asyncio
import json
import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="ai_cook_test_"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["MEDIA_DIR"] = str(_TMP / "uploads")
os.environ["DASHSCOPE_API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage, AIMessageChunk  # noqa: E402

from ai_cook.core.config import Settings  # noqa: E402
from ai_cook.infra.db import engine, init_db  # noqa: E402
from ai_cook.main import app  # noqa: E402
from ai_cook.services.chat_service import ChatService  # noqa: E402

PHONE = "13800138000"
PASSWORD = "supersecret123"


class FakeGraph:
    """记录传入的 state，直接返回固定答案。"""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls: list[dict] = []

    async def ainvoke(self, state: dict, config: dict | None = None) -> dict:
        self.calls.append(state)
        return {"messages": [*state["messages"], AIMessage(content=self.answer)]}

    async def astream(self, state: dict, config: dict | None = None, stream_mode: str = "messages"):
        self.calls.append(state)
        for piece in ("建议", "多吃蔬菜"):
            yield AIMessageChunk(content=piece), {}


class FakeSummarizer:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def ainvoke(self, prompt: str) -> AIMessage:
        self.prompts.append(prompt)
        return AIMessage(content="摘要：用户想减脂，忌口海鲜。")


@pytest.fixture(scope="module")
def env():
    asyncio.run(init_db())
    asyncio.run(engine.dispose())

    text_graph = FakeGraph("建议多吃蔬菜，少油少盐。")
    vision_graph = FakeGraph("图片里是新鲜西兰花，建议清炒。")
    summarizer = FakeSummarizer()
    app.state.chat_service = ChatService(
        text_graph=text_graph,
        vision_graph=vision_graph,
        summarizer=summarizer,
        settings=Settings(summary_trigger_tokens=100, history_keep_messages=2),
    )
    client = TestClient(app)
    client.post("/api/auth/register", json={"phone": PHONE, "password": PASSWORD})
    login = client.post("/api/auth/login", json={"phone": PHONE, "password": PASSWORD}).json()
    headers = {"Authorization": f"Bearer {login['data']['access_token']}"}
    return client, headers, text_graph, vision_graph, summarizer


def test_chat_persists_history(env):
    client, headers, text_graph, _, _ = env
    first = client.post(
        "/api/chat", json={"message": "我想减脂，晚餐吃什么好？"}, headers=headers
    ).json()
    assert first["code"] == 200
    thread_id = first["data"]["thread_id"]

    second = client.post(
        "/api/chat",
        json={"message": "再给我一个低油的菜谱。", "thread_id": thread_id},
        headers=headers,
    ).json()
    assert second["data"]["thread_id"] == thread_id

    detail = client.get(f"/api/threads/{thread_id}", headers=headers).json()["data"]
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    assert detail["messages"][0]["content"] == "我想减脂，晚餐吃什么好？"
    assert detail["title"] == "我想减脂，晚餐吃什么好？"
    assert text_graph.calls[-1]["summary"] is None


def test_upload_and_vision_chat(env):
    client, headers, _, vision_graph, _ = env
    upload = client.post(
        "/api/files",
        files={"file": ("broccoli.png", b"\x89PNG\r\n\x1a\ndemo", "image/png")},
        headers=headers,
    ).json()
    assert upload["code"] == 200
    assert upload["data"]["kind"] == "image"

    url = upload["data"]["url"]
    assert client.get(url).status_code == 200

    chat = client.post(
        "/api/chat", json={"message": "这个食材怎么吃？", "attachments": [url]}, headers=headers
    ).json()
    assert chat["code"] == 200
    last_message = vision_graph.calls[-1]["messages"][-1]
    assert isinstance(last_message.content, list)
    assert any(part["type"] == "image_url" for part in last_message.content)

    thread_detail = client.get(f"/api/threads/{chat['data']['thread_id']}", headers=headers).json()
    attachments = thread_detail["data"]["messages"][0]["attachments"]
    assert attachments[0]["url"] == url
    assert attachments[0]["kind"] == "image"


def test_reject_unsupported_upload(env):
    client, headers, _, _, _ = env
    response = client.post(
        "/api/files",
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers=headers,
    )
    assert response.status_code == 415
    assert response.json()["code"] == 415


def test_summary_triggered_when_context_too_long(env):
    client, headers, text_graph, _, summarizer = env
    thread_id = client.post("/api/threads", json={}, headers=headers).json()["data"]["id"]

    long_message = "我今天想吃清淡一点的家常菜，" * 8
    for _ in range(3):
        assert (
            client.post(
                "/api/chat",
                json={"message": long_message, "thread_id": thread_id},
                headers=headers,
            ).json()["code"]
            == 200
        )

    assert summarizer.prompts, "上下文超限后应触发摘要"
    assert text_graph.calls[-1]["summary"] == "摘要：用户想减脂，忌口海鲜。"
    # 摘要覆盖的旧消息不再进入 prompt，只保留最近 2 条
    assert len(text_graph.calls[-1]["messages"]) == 3


def test_stream_persists_message(env):
    client, headers, _, _, _ = env
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"message": "流式回答一下晚餐建议"},
        headers=headers,
    ) as response:
        body = "".join(response.iter_text())
    assert "event: token" in body
    assert "event: done" in body

    done_line = next(line for line in body.splitlines() if "thread_id" in line)
    thread_id = json.loads(done_line.removeprefix("data: "))["thread_id"]
    detail = client.get(f"/api/threads/{thread_id}", headers=headers).json()["data"]
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["content"] == "建议多吃蔬菜"


def test_thread_list_and_delete(env):
    client, headers, _, _, _ = env
    created = client.post("/api/threads", json={"title": "控糖饮食"}, headers=headers).json()
    thread_id = created["data"]["id"]
    assert created["message"] == "创建成功"

    listed = client.get("/api/threads", headers=headers).json()["data"]
    assert any(t["id"] == thread_id for t in listed)

    deleted = client.delete(f"/api/threads/{thread_id}", headers=headers).json()
    assert deleted["message"] == "会话已删除"
    assert client.get(f"/api/threads/{thread_id}", headers=headers).status_code == 404


def test_requires_login(env):
    client, _, _, _, _ = env
    assert client.post("/api/chat", json={"message": "你好"}).status_code == 401
    assert client.get("/api/threads").status_code == 401
