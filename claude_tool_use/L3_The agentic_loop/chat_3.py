# L3: 智能体循环（Agentic Loop） L4 和 L5 以此为基础。
# 这个示例展示了如何让 Claude 在一个循环中反复调用工具，直到任务完成。
# do-while 循环发信息，每次result添加到messages里，直到stop_reason不是tool_use了，才结束循环。

import json
import anthropic

# 创建 Anthropic 客户端实例（会自动读取环境变量 ANTHROPIC_API_KEY）
client = anthropic.Anthropic()

# ============================================================
# 第一步：定义工具列表（Tool Definition）
# 这里我们定义了一个"创建日历事件"的工具。
# Claude 不会真的去调用这个工具，它只是根据工具的描述（description）
# 和输入参数的 JSON Schema（input_schema）来决定何时使用、如何填参数。
# ============================================================
tools = [
    {
        "name": "create_calendar_event",                          # 工具名称，Claude 会通过这个名称来"调用"工具
        "description": "Create a calendar event with attendees and optional recurrence.",  # 工具描述，帮助 Claude 理解工具的用途
        "input_schema": {                                         # 输入参数的 JSON Schema，定义工具接受哪些参数
            "type": "object",
            "properties": {
                "title": {"type": "string"},                      # 事件标题
                "start": {"type": "string", "format": "date-time"},  # 开始时间（ISO 8601 格式）
                "end": {"type": "string", "format": "date-time"},    # 结束时间（ISO 8601 格式）
                "attendees": {                                    # 参会人员列表
                    "type": "array",
                    "items": {"type": "string", "format": "email"},  # 每个元素是一个邮箱地址
                },
                "recurrence": {                                   # 重复规则（可选）
                    "type": "object",
                    "properties": {
                        "frequency": {"enum": ["daily", "weekly", "monthly"]},  # 重复频率：每天/每周/每月
                        "count": {"type": "integer", "minimum": 1},             # 重复次数
                    },
                },
            },
            "required": ["title", "start", "end"],               # 必填字段：标题、开始时间、结束时间
        },
    }
]


# ============================================================
# 第二步：定义工具的实际执行函数
# 当 Claude 请求调用工具时，我们需要在本地真正执行这个工具，
# 然后把结果返回给 Claude。
# 这里是一个模拟实现，实际项目中你会调用真实的日历 API。
# ============================================================
def run_tool(name, tool_input):
    """根据工具名称执行对应的操作，返回结果字典"""
    if name == "create_calendar_event":
        # 模拟创建日历事件：返回事件 ID、状态和标题
        # 在真实场景中，这里会调用 Google Calendar API、Outlook API 等
        return {"event_id": "evt_123", "status": "created", "title": tool_input["title"]}
    # 如果工具名称不匹配，返回错误信息
    return {"error": f"Unknown tool: {name}"}


# ============================================================
# 第三步：构建初始对话消息
# messages 列表保存完整的对话历史，每一轮对话都能看到之前的上下文。
# 这对于智能体循环至关重要——Claude 需要知道之前做了什么。
# ============================================================
messages = [
    {
        "role": "user",
        "content": "Schedule a weekly team standup every Monday at 9am for the next 4 weeks. "
                   "Invite the whole team: alice@example.com, bob@example.com, carol@example.com.",
        # 用户请求：安排每周一上午9点的团队站会，持续4周，邀请三位团队成员
    }
]

# ============================================================
# 第四步：发送第一次 API 请求
# ============================================================
response = client.messages.create(
    model="claude-opus-4-6",                    # 使用的模型
    max_tokens=1024,                              # 最大输出 token 数
    tools=tools,                                  # 把工具定义传给 Claude，让它知道有哪些工具可用
    tool_choice={
        "type": "auto",                           # "auto" 表示让 Claude 自己决定是否使用工具
        "disable_parallel_tool_use": True,         # 禁用并行工具调用，每次只调用一个工具
                                                   # 这样循环逻辑更简单，每次只处理一个工具请求
    },
    messages=messages,                            # 传入完整对话历史
)

# ============================================================
# 第五步：智能体循环（Agentic Loop）—— 这是核心！
#
# 工作原理：
#   1. Claude 分析用户请求，决定需要调用工具 → stop_reason == "tool_use"
#   2. 我们从响应中提取工具调用信息（工具名、参数）
#   3. 在本地执行该工具，得到结果
#   4. 把 Claude 的响应（assistant）和工具结果（tool_result）都追加到消息历史
#   5. 再次调用 API，让 Claude 根据工具结果继续处理
#   6. 重复以上步骤，直到 Claude 认为任务完成，不再请求工具（stop_reason != "tool_use"）
#
# 关键点：
# - stop_reason == "tool_use"：Claude 想调用工具，需要我们执行后返回结果
# - stop_reason == "end_turn"：Claude 认为对话结束，给出了最终回复
# ============================================================
while response.stop_reason == "tool_use":
    # 从 Claude 的响应内容中找到第一个 tool_use 类型的块（block）
    # response.content 是一个列表，可能包含 text 块和 tool_use 块
    tool_use = next(block for block in response.content if block.type == "tool_use")

    # 执行工具：用 Claude 提供的工具名和输入参数调用我们的 run_tool 函数
    result = run_tool(tool_use.name, tool_use.input)

    # 将 Claude 的回复（包含 tool_use 请求）追加到消息历史中
    # 注意：必须保留完整的 response.content，因为里面可能同时包含文字说明和工具调用
    messages.append({"role": "assistant", "content": response.content})

    # 将工具执行结果作为 "user" 角色的消息追加到历史中
    # 这是 Anthropic API 的约定：工具结果以 tool_result 类型的消息返回
    messages.append(
        {
            "role": "user",                       # 工具结果必须以 "user" 角色发送
            "content": [
                {
                    "type": "tool_result",        # 消息类型：工具结果
                    "tool_use_id": tool_use.id,   # 关联到对应的 tool_use 请求（通过 ID 匹配）
                    "content": json.dumps(result), # 工具执行的结果，序列化为 JSON 字符串
                }
            ],
        }
    )

    # 带着更新后的完整对话历史，再次调用 Claude
    # Claude 会看到工具结果，然后决定：是继续调用工具，还是给出最终回复
    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        tools=tools,
        tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        messages=messages,
    )

# ============================================================
# 第六步：循环结束，提取最终的文本回复
# 当 Claude 不再请求工具时（stop_reason == "end_turn"），
# 它会返回一个包含 text 类型块的响应，这就是给用户的最终回答。
# ============================================================
final_block = next(block for block in response.content if block.type == "text")
print(final_block.text)

# ============================================================
# 整体流程总结：
#
# 用户消息 → Claude 分析 → 请求调用工具 → 我们执行工具 → 返回结果给 Claude
#     ↑                                                          ↓
#     └──────────── 循环，直到 Claude 给出最终回复 ←──────────────┘
#
# 这就是"智能体循环"的核心思想：
# Claude 作为"大脑"负责思考和决策，工具作为"手脚"负责执行具体操作。
# 循环机制让 Claude 可以多步骤地完成复杂任务。
# ============================================================