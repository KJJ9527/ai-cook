"""Agent 图：agent 节点 -> 条件判断 -> 工具节点 -> 回到 agent，直到模型不再调用工具。"""

from collections.abc import Sequence

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from ai_cook.agents.tools import TOOLS
from ai_cook.core.llm import build_chat_model
from ai_cook.infra.checkpointer import build_checkpointer

SYSTEM_PROMPT = (
    "你是中餐厨房助手。回答菜谱问题时先用工具查菜谱库，不要凭记忆编造食材和步骤。"
    "回答简洁，用中文。没有把握时直接说明。"
)


def build_graph(
    model: BaseChatModel | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    llm = (model or build_chat_model()).bind_tools(TOOLS)

    async def call_model(state: MessagesState) -> dict[str, list[BaseMessage]]:
        messages: Sequence[BaseMessage] = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        return {"messages": [await llm.ainvoke(messages)]}

    builder = StateGraph(MessagesState)
    builder.add_node("agent", call_model)
    builder.add_node("tools", ToolNode(TOOLS))

    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    builder.add_edge("tools", "agent")

    return builder.compile(checkpointer=checkpointer or build_checkpointer())
