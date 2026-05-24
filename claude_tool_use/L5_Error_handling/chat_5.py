# L5: 错误处理（Error Handling）
# 这个示例在 L4 的基础上增加了工具执行的错误处理机制。
# 核心思想：工具执行可能失败，我们需要把错误信息优雅地传回给 Claude，
# 让它能够重试、调整参数、或向用户请求澄清，而不是让程序直接崩溃。

import json
import anthropic

client = anthropic.Anthropic()

# ============================================================
# 第一步：定义工具列表（和 L4 相同）
# ============================================================
tools = [
    {
        "name": "create_calendar_event",
        "description": "Create a calendar event with attendees and optional recurrence.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "start": {"type": "string", "format": "date-time"},
                "end": {"type": "string", "format": "date-time"},
                "attendees": {
                    "type": "array",
                    "items": {"type": "string", "format": "email"},
                },
                "recurrence": {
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
    {
        "name": "list_calendar_events",
        "description": "List all calendar events on a given date.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "format": "date"},
            },
            "required": ["date"],
        },
    },
]


# ============================================================
# 第二步：定义工具执行函数（增加了业务校验逻辑）
# 与 L4 的关键区别：
#   - 增加了参数校验：参会人数超过10人时抛出异常
#   - 未知工具名也抛出异常（而不是返回错误字典）
# 这些异常会被外层的 try/except 捕获并优雅地传回给 Claude
# ============================================================
def run_tool(name, tool_input):
    """根据工具名称执行对应操作，可能抛出异常"""
    if name == "create_calendar_event":
        # 【业务校验】检查参会人数是否超过上限
        # 这模拟了真实 API 的限制（例如日历 API 限制单次邀请人数）
        if "attendees" in tool_input and len(tool_input["attendees"]) > 10:
            raise ValueError("Too many attendees (max 10)")
        return {"event_id": "evt_123", "status": "created", "title": tool_input["title"]}
    if name == "list_calendar_events":
        return {"events": [{"title": "Existing meeting", "start": "14:00", "end": "15:00"}]}
    # 未知工具名直接抛异常
    raise ValueError(f"Unknown tool: {name}")


# ============================================================
# 第三步：构建初始对话消息
# 注意：这里故意构造了一个会触发错误的请求——
# 邀请了15个人（user0 到 user14），超过了工具的10人上限。
# 目的是测试错误处理流程。
# ============================================================
messages = [
    {
        "role": "user",
        "content": "Schedule an all-hands with everyone: "
                   + ", ".join(f"user{i}@example.com" for i in range(15)),
        # 共15个邮箱地址，超过了 run_tool 中设置的10人上限
    }
]

# ============================================================
# 第四步：发送第一次 API 请求
# ============================================================
response = client.messages.create(
    model="claude-opus-4-6",
    max_tokens=1024,
    tools=tools,
    messages=messages,
)

# ============================================================
# 第五步：智能体循环（带错误处理）
#
# 与 L4 的核心区别在于 try/except 错误处理：
#
# 正常情况（工具执行成功）：
#   → 返回 {"type": "tool_result", "content": "结果JSON"}
#
# 异常情况（工具执行失败）：
#   → 返回 {"type": "tool_result", "content": "错误信息", "is_error": True}
#   → is_error: True 是关键标志！它告诉 Claude 这次工具调用失败了
#   → Claude 收到错误信息后会：
#     a) 尝试修正参数重新调用（比如减少参会人数）
#     b) 向用户请求澄清或更多信息
#     c) 告知用户操作失败并给出建议
#
# 本例的预期流程：
#   1. Claude 尝试创建包含15人的事件 → 工具报错 "Too many attendees (max 10)"
#   2. Claude 收到错误后，可能会：
#      - 拆分成多个事件
#      - 或者询问用户如何处理
#      - 或者告知用户限制并请求更多信息（如时间）
# ============================================================
while response.stop_reason == "tool_use":
    tool_results = []
    for block in response.content:
        if block.type == "tool_use":
            try:
                # 尝试执行工具
                result = run_tool(block.name, block.input)
                # 执行成功：正常返回结果
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                    }
                )
            except Exception as exc:
                # 【L5 的核心】执行失败：捕获异常，将错误信息传回给 Claude
                # 关键字段 is_error: True 告诉 Claude 这是一个错误结果
                # Claude 会根据错误信息智能地决定下一步行动
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,       # 仍然需要通过 ID 配对
                        "content": str(exc),            # 错误信息作为内容传递给 Claude
                        "is_error": True,               # 【关键】标记这是一个错误结果
                    }
                )

    # 将 Claude 的回复和工具结果追加到消息历史（和 L4 相同）
    messages.append({"role": "assistant", "content": response.content})
    messages.append({"role": "user", "content": tool_results})

    # 再次调用 Claude，让它根据工具结果（包括错误）继续处理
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
#   用户："安排一个全员会议，邀请15个人"
#     ↓
#   Claude 调用 create_calendar_event（带15个邮箱）
#     ↓
#   run_tool 抛出异常："Too many attendees (max 10)"
#     ↓
#   我们捕获异常，返回 {is_error: True, content: "Too many attendees (max 10)"}
#     ↓
#   Claude 收到错误，智能地决定不再盲目重试
#   而是向用户请求补充信息（如会议时间），以便后续分批处理
#
# L5 错误处理的核心原则：
# ┌──────────────────────────────────────────────────────────────┐
# │ 1. 不要让程序崩溃：用 try/except 捕获所有工具执行异常         │
# │ 2. 把错误传给 Claude：通过 is_error: True 标志                │
# │ 3. 让 Claude 决定如何应对：重试、调整参数、或询问用户          │
# │ 4. 错误信息要有意义：帮助 Claude 理解问题所在                  │
# └──────────────────────────────────────────────────────────────┘