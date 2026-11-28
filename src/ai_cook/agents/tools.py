"""工具定义：模型通过 tool schema 决定何时调用。"""

import json

from langchain_core.tools import tool

_RECIPES: dict[str, dict[str, object]] = {
    "番茄炒蛋": {
        "ingredients": ["番茄 2 个", "鸡蛋 3 个", "盐", "糖少许", "葱花"],
        "steps": ["鸡蛋打散炒至半熟盛出", "番茄切块下锅炒出汁", "回锅鸡蛋翻匀调味", "撒葱花出锅"],
        "minutes": 10,
    },
    "青椒肉丝": {
        "ingredients": ["猪里脊 200g", "青椒 2 个", "生抽", "淀粉", "蒜"],
        "steps": ["肉丝加生抽淀粉抓匀腌 10 分钟", "热油滑散肉丝盛出", "炒香蒜末和青椒", "回锅肉丝调盐出锅"],
        "minutes": 20,
    },
    "紫菜蛋花汤": {
        "ingredients": ["紫菜一小把", "鸡蛋 1 个", "虾皮", "香油"],
        "steps": ["水开下紫菜虾皮", "淋入蛋液成蛋花", "加盐和香油即可"],
        "minutes": 8,
    },
}


@tool
def search_recipes(keyword: str) -> str:
    """按菜名或食材关键词搜索菜谱，返回匹配的菜名和耗时。"""
    hits = [
        {"name": name, "minutes": data["minutes"]}
        for name, data in _RECIPES.items()
        if keyword in name or keyword in "".join(str(i) for i in data["ingredients"])
    ]
    if not hits:
        return f"没有找到与“{keyword}”相关的菜谱"
    return json.dumps(hits, ensure_ascii=False)


@tool
def get_recipe(name: str) -> str:
    """获取指定菜名的完整菜谱，包括食材清单和烹饪步骤。"""
    data = _RECIPES.get(name)
    if data is None:
        return f"菜谱库中没有“{name}”"
    return json.dumps({"name": name, **data}, ensure_ascii=False)


TOOLS = [search_recipes, get_recipe]
