"""会话状态存储：目前用内存，生产环境换成 Postgres checkpointer 即可。"""

from langgraph.checkpoint.memory import InMemorySaver


def build_checkpointer() -> InMemorySaver:
    return InMemorySaver()
