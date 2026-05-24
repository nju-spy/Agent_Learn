# L4: 多工具 + 并行调用（Multiple Tools, Parallel Calls）
# 这个示例在 L3 的基础上进行了两个重要升级：
#   1. 定义了多个工具（创建事件 + 查询事件），Claude 可以根据需要选择使用
#   2. 支持并行工具调用——Claude 可以在一次响应中同时请求多个工具调用

import json
import anthropic

# 创建 Anthropic 客户端实例
client = anthropic.Anthropic()

# ============================================================
# 第一步：定义多个工具
# 与 L3 不同，这里定义了两个工具：
#   - create_calendar_event：创建日历事件
#   - list_calendar_events：查询某天的日历事件
# Claude 会根据用户的请求自行判断需要调用哪个（或哪些）工具
# ============================================================
tools = [
    # 工具 1：创建日历事件（和 L3 相同）
    {
        "name": "create_calendar_event",
        "description": "Create a calendar event with attendees and optional recurrence.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},                         # 事件标题
                "start": {"type": "string", "format": "date-time"},  # 开始时间
                "end": {"type": "string", "format": "date-time"},    # 结束时间
                "attendees": {                                       # 参会人员邮箱列表
                    "type": "array",
                    "items": {"type": "string", "format": "email"},
                },
                "recurrence": {                                      # 重复规则（可选）
                    "type": "object",
                    "properties": {
                        "frequency": {"enum": ["daily", "weekly", "monthly"]},
                        "count": {"type": "integer", "minimum": 1},
                    },
                },
            },
            "required": ["title", "start", "end"],
        },
    },
    # 工具 2：查询日历事件（新增！）
    # 这个工具让 Claude 能够先查看现有的日程安排，再决定如何创建新事件
    {
        "name": "list_calendar_events",
        "description": "List all calendar events on a given date.",   # 列出指定日期的所有日历事件
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "format": "date"},        # 要查询的日期（YYYY-MM-DD 格式）
            },
            "required": ["date"],                                     # 日期是必填字段
        },
    },
]


# ============================================================
# 第二步：定义工具的实际执行函数（模型如果调用工具了，给它返回结果）
# 根据工具名称分发到不同的处理逻辑
# ============================================================
def run_tool(name, tool_input):
    """根据工具名称执行对应的操作，返回结果字典"""
    if name == "create_calendar_event":
        # 模拟创建日历事件
        return {"event_id": "evt_123", "status": "created", "title": tool_input["title"]}
    if name == "list_calendar_events":
        # 模拟查询日历事件：返回一个已有的会议（下午2点到3点）
        # Claude 看到这个结果后，会避开这个时间段来安排新会议
        return {"events": [{"title": "Existing meeting", "start": "14:00", "end": "15:00"}]}
    return {"error": f"Unknown tool: {name}"}


# ============================================================
# 第三步：构建初始对话消息
# 用户的请求涉及两步操作：
#   1. 先查看下周一的日程（需要调用 list_calendar_events）
#   2. 再安排一个不冲突的计划会议（需要调用 create_calendar_event）
# Claude 需要自行规划这两步的执行顺序
# ============================================================
messages = [
    {
        "role": "user",
        "content": "Check what I have next Monday, then schedule a planning session that avoids any conflicts.",
        # 用户请求：查看下周一的日程，然后安排一个不与现有日程冲突的计划会议
    }
]

# ============================================================
# 第四步：发送第一次 API 请求
# 注意：与 L3 不同，这里没有设置 disable_parallel_tool_use
# 这意味着 Claude 可以在一次响应中同时请求调用多个工具（并行调用）
# ============================================================
response = client.messages.create(
    model="claude-opus-4-6",
    max_tokens=1024,
    tools=tools,            # 传入所有工具定义，Claude 可以从中选择
    messages=messages,
    # 注意：没有设置 tool_choice，默认就是 "auto"
    # 也没有设置 disable_parallel_tool_use，所以默认允许并行调用
)

# ============================================================
# 第五步：智能体循环（Agentic Loop）—— 支持并行工具调用
#
# 与 L3 的关键区别：
# L3：每次响应只处理一个 tool_use 块（因为禁用了并行调用）
# L4：每次响应可能包含多个 tool_use 块，需要全部处理
#
# 例如，Claude 可能在一次响应中同时请求：
#   - 查询周一的日程
#   - 查询周二的日程
# 我们需要把所有工具的结果一起返回
#
# 实际的对话流程（本例）：
# 第1轮循环：Claude 调用 list_calendar_events 查看周一日程
#           → 我们返回结果：下午2-3点有会议
# 第2轮循环：Claude 调用 create_calendar_event 在不冲突的时间创建会议
#           → 我们返回结果：事件已创建
# 循环结束：Claude 给出最终总结
# ============================================================
while response.stop_reason == "tool_use":
    # 【关键区别】遍历响应中的所有内容块，处理每一个 tool_use 请求
    # 一次响应中可能包含多个 tool_use 块（并行调用的情况），需要循环
    tool_results = []
    for block in response.content:
        if block.type == "tool_use":
            # 执行每个工具调用，收集结果
            result = run_tool(block.name, block.input)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,       # 每个结果通过 ID 与对应的工具请求配对
                    "content": json.dumps(result),
                }
            )

    # 将 Claude 的回复（可能包含多个 tool_use 块和文字说明）追加到消息历史
    messages.append({"role": "assistant", "content": response.content})

    # 【关键区别】将所有工具结果作为一条 user 消息返回
    # tool_results 列表中可能有多个 tool_result，它们在同一条消息中一起发送
    # 这告诉 Claude："你请求的所有工具都执行完了，结果在这里"
    messages.append({"role": "user", "content": tool_results})

    # 带着更新后的完整对话历史，再次调用 Claude
    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        tools=tools,
        messages=messages,
    )

# ============================================================
# 第六步：提取并输出最终回复
# ============================================================
final_block = next(block for block in response.content if block.type == "text")
print(final_block.text)

# ============================================================
# 整体流程总结（本例的实际执行过程）：
#
#   用户："查看下周一日程，然后安排一个不冲突的计划会议"
#     ↓
#   Claude 思考："我需要先查看日程" → 调用 list_calendar_events
#     ↓
#   我们执行工具 → 返回结果：下午2-3点有会议
#     ↓
#   Claude 思考："2-3点有会议，我安排上午10点" → 调用 create_calendar_event
#     ↓
#   我们执行工具 → 返回结果：事件已创建
#     ↓
#   Claude 生成最终回复："已安排好，以下是你的周一日程..."
#
# L3 vs L4 对比：
# ┌─────────────────┬──────────────────┬──────────────────────┐
# │                 │ L3 (单工具)   │ L4 (多工具+并行)  │
# ├─────────────────┼──────────────────┼──────────────────────┤
# │ 工具数量         │ 1 个             │ 多个                  │
# │ 每轮调用数       │ 只处理 1 个       │ 处理所有 tool_use 块  │
# │ disable_parallel │ True（禁用并行）  │ 未设置（允许并行）     │
# │ 结果返回方式     │ 单个 tool_result  │ 多个 tool_result 一起 │
# └─────────────────┴──────────────────┴──────────────────────┘
# ============================================================