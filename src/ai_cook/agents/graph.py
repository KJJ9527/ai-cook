"""Agent 图：agent 节点 -> 条件判断 -> 工具节点 -> 回到 agent，直到模型不再调用工具。

历史消息由服务层从数据库装载后传入，图本身不持有会话状态。
"""

from collections.abc import Sequence

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from ai_cook.agents.tools import TOOLS
from ai_cook.core.llm import build_chat_model

SYSTEM_PROMPT = (
    "你是 AI 健康厨房助手，擅长食材烹饪与营养健康管理。"
    "回答烹饪问题时给出食材用量、关键步骤和火候提示；"
    "回答健康问题时结合用户的目标（减脂、控糖、增肌等）给出可执行的饮食和生活方式建议。"
    "用户可能发来食材、菜品或厨房照片，请结合画面判断食材种类和新鲜度、菜品组成与烹饪方式，看不清时直接说明。"
    "视频本期只做存储不做解析，不要假装看过视频内容。"
    "涉及疾病诊断、用药或急症时提醒用户及时就医，不做医疗诊断。"
    "回答简洁、分点、使用中文。"
)


class AgentState(MessagesState):
    """在消息之外携带历史摘要，用于压缩超长上下文。"""

    summary: str | None


def build_graph(model: BaseChatModel | None = None) -> CompiledStateGraph:
    llm = (model or build_chat_model()).bind_tools(TOOLS)

    async def call_model(state: AgentState) -> dict[str, list[BaseMessage]]:
        system = SYSTEM_PROMPT
        if state.get("summary"):
            system += f"\n\n以下是本会话更早内容的摘要，请结合它继续回答：\n{state['summary']}"
        messages: Sequence[BaseMessage] = [SystemMessage(content=system), *state["messages"]]
        return {"messages": [await llm.ainvoke(messages)]}

    builder = StateGraph(AgentState)
    builder.add_node("agent", call_model)
    builder.add_node("tools", ToolNode(TOOLS))

    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    builder.add_edge("tools", "agent")

    return builder.compile()
