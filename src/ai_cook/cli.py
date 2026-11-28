"""命令行入口：`uv run ai-cook`。"""


def main() -> None:
    import uvicorn

    uvicorn.run("ai_cook.main:app", host="127.0.0.1", port=8000)
