# ============================================================
# L2: 单工具、单轮对话（Single tool, single turn）
# 这是 Claude 工具调用的最基础示例
# ============================================================

import json
import anthropic

# ------------------------------------------------------------
# 1. 创建客户端
# ------------------------------------------------------------
client = anthropic.Anthropic()

# ------------------------------------------------------------
# 2. 定义工具列表
#    每个工具是一个字典，包含：
#      - name:         工具名称（Claude 会在调用时引用这个名字）
#      - description:  工具的自然语言描述（帮助 Claude 判断何时该使用此工具）
#      - input_schema: JSON Schema 格式的参数定义
#                      告诉 Claude 这个工具需要哪些参数、每个参数的类型和约束
#
#    本例只定义了一个工具：create_calendar_event（创建日历事件）
#    它的参数结构包括：
#      - title（标题）：必填，字符串
#      - start（开始时间）：必填，日期时间格式
#      - end（结束时间）：必填，日期时间格式
#      - attendees（参会者）：可选，邮箱地址数组
#      - recurrence（重复规则）：可选，嵌套对象，包含频率和次数
# ------------------------------------------------------------
tools = [
    {
        "name": "create_calendar_event",
        "description": "Create a calendar event with attendees and optional recurrence.",
        # input_schema 是标准的 JSON Schema 对象
        # 它描述了 Claude 调用工具时应该传递的参数结构
        "input_schema": {
            "type": "object",  # 最外层是一个对象（字典）
            "properties": {
                # 事件标题，简单字符串
                "title": {"type": "string"},
                # 开始时间，ISO 8601 日期时间格式（如 "2025-07-14T10:00:00"）
                "start": {"type": "string", "format": "date-time"},
                # 结束时间，同上
                "end": {"type": "string", "format": "date-time"},
                # 参会者列表 —— 这是一个数组（array），每个元素是邮箱格式的字符串
                "attendees": {
                    "type": "array",
                    "items": {"type": "string", "format": "email"},
                },
                # 重复规则 —— 这是一个嵌套对象（nested object），展示了工具参数可以很复杂
                "recurrence": {
                    "type": "object",
                    "properties": {
                        # 重复频率：只能是 daily/weekly/monthly 三选一
                        "frequency": {"enum": ["daily", "weekly", "monthly"]},
                        # 重复次数：正整数，最小为 1
                        "count": {"type": "integer", "minimum": 1},
                    },
                },
            },
            # 必填字段 —— 只有这三个是必须的，attendees 和 recurrence 是可选的
            "required": ["title", "start", "end"],
        },
    }
]

# ------------------------------------------------------------
# 3. 第一次 API 调用：发送用户请求 + 工具定义
#    Claude 会根据用户的请求内容和工具描述，自动判断是否需要调用工具
#
#    参数说明：
#    - model:       使用的模型
#    - max_tokens:  最大输出 token 数
#    - tools:       可用工具列表（上面定义的）
#    - tool_choice: 工具选择策略
#        - "auto": Claude 自主决定是否调用工具（推荐）
#        - disable_parallel_tool_use: True 表示禁止一次调用多个工具
#    - messages:    对话历史，这里只有一条用户消息
# ------------------------------------------------------------
response = client.messages.create(
    model="claude-opus-4-6",
    max_tokens=1024,
    tools=tools,
    tool_choice={"type": "auto", "disable_parallel_tool_use": True},
    messages=[
        {
            "role": "user",
            "content": "Schedule a 30-minute sync with alice@example.com and bob@example.com next Monday at 10am.",
        }
    ],
)

# ------------------------------------------------------------
# 4. 解析第一次响应
#    当 Claude 决定调用工具时：
#    - stop_reason 会是 "tool_use"（而不是正常结束的 "end_turn"）
#    - response.content 是一个数组，可能包含：
#        - text 块：Claude 的思考或说明文字（可选）
#        - tool_use 块：工具调用请求，包含工具名和参数
# ------------------------------------------------------------

# 打印停止原因 —— 应该是 "tool_use"，说明 Claude 想调用工具
print(f"stop_reason: {response.stop_reason}")

# 从 content 数组中找到 tool_use 类型的块
# 注意：不能假设它在固定位置（比如第一个），因为前面可能有 text 块
# 所以用 next() + 生成器表达式来查找
tool_use = next(block for block in response.content if block.type == "tool_use")

# 打印 Claude 选择的工具名称和生成的参数
print(f"Tool: {tool_use.name}") # create_calendar_event
print(f"Input: {tool_use.input}")

# ------------------------------------------------------------
# 5. 执行工具（你的业务逻辑）
#    在真实系统中，这里应该调用实际的日历 API（如 Google Calendar）
#    来创建事件，然后拿到返回结果
#    本例中为了简单，直接硬编码一个模拟结果
# ------------------------------------------------------------
result = {"event_id": "evt_123", "status": "created"}

# ------------------------------------------------------------
# 6. 第二次 API 调用：把工具执行结果发回给 Claude
#    关键点：
#    a) 必须包含完整的对话历史（用户消息 → 助手响应 → 工具结果）
#    b) 助手的上一次响应（包含 tool_use 块）必须原样放入 messages
#    c) 工具结果放在一个 role="user" 的消息中，类型为 "tool_result"
#    d) tool_use_id 必须和上面 tool_use.id 匹配，这样 Claude 才知道
#       这个结果是对应哪次工具调用的
# ------------------------------------------------------------
followup = client.messages.create(
    model="claude-opus-4-6",
    max_tokens=1024,
    tools=tools,  # 仍然需要传入工具定义（即使这轮可能不再调用）
    tool_choice={"type": "auto", "disable_parallel_tool_use": True},
    messages=[
        # 消息 1：原始用户请求（保持完整对话历史）
        {
            "role": "user",
            "content": "Schedule a 30-minute sync with alice@example.com and bob@example.com next Monday at 10am.",
        },
        # 消息 2：Claude 的上一次响应（包含 tool_use 块）
        # 注意这里直接使用 response.content，它会自动序列化
        {"role": "assistant", "content": response.content},
        # 消息 3：工具执行结果
        # role 是 "user"（因为工具结果从 Claude 的视角看是外部输入）
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",               # 类型标记：这是工具结果
                    "tool_use_id": tool_use.id,           # 必须匹配之前的 tool_use.id
                    "content": json.dumps(result),        # 工具返回的结果（JSON 字符串）
                }
            ],
        },
    ],
)

# ------------------------------------------------------------
# 7. 解析最终响应
#    Claude 拿到工具结果后，会生成自然语言的最终回复
#    此时 stop_reason 应该是 "end_turn"（正常结束）
#    content 中包含 text 类型的块，就是给用户看的最终答案
# ------------------------------------------------------------
print(f"stop_reason: {followup.stop_reason}")

# 从 content 中找到 text 块并打印最终回复
final_text = next(block for block in followup.content if block.type == "text")
print(final_text.text)