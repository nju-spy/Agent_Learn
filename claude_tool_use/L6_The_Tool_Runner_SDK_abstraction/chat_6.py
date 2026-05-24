'''
L6: Tool Runner SDK 抽象层   SDK = Software Development Kit（软件开发工具包）
这是 build-a-tool-using-agent.mdx 中 <CodeSource> 的源代码
┌─────────────────────────────────────────────────────────────────┐
│                     之前的代码（L5）                             │
│                                                                 │
│  需要自己做的事情：                                              │
│                                                                 │
│  ① 手写 JSON Schema 定义工具         （~30 行）                  │
│  ② 手写 run_tool 分发函数            （~10 行）                  │
│  ③ 手写 while 循环                   （~25 行）                  │
│  ④ 手写 try/except 错误处理          （包含在 ③ 中）             │
│  ⑤ 手动维护 messages 历史            （包含在 ③ 中）             │
│  ⑥ 手动多次调用 client.messages.create                          │
│                                                                 │
│  总计：~80+ 行代码                                               │
└─────────────────────────────────────────────────────────────────┘

                          ↓  SDK 把 ①②③④⑤⑥ 全部封装了

┌─────────────────────────────────────────────────────────────────┐
│                     SDK 代码（L6）                                │
│                                                                 │
│  只需要做的事情：                                                │
│                                                                 │
│  ① 用 @beta_tool 装饰器定义函数       （函数本身就是工具定义）    │
│  ② 调用 tool_runner(...).until_done() （一行完成整个循环）       │
│                                                                 │
│  总计：~30 行代码                                                │
└─────────────────────────────────────────────────────────────────┘
'''

import json
import anthropic
from anthropic import beta_tool  # 导入 beta_tool 装饰器，用于将普通函数声明为可供 Claude 调用的工具

# 创建 Anthropic API 客户端实例
client = anthropic.Anthropic()


# ==================== 工具定义 ====================

# @beta_tool 装饰器：将这个普通 Python 函数注册为一个"工具"；用装饰器 + 类型注解自动生成 tools，不用 手写 JSON Schema
# Claude 可以在对话过程中自动决定是否调用这个工具
# 装饰器会自动根据函数签名和 docstring 生成工具的 JSON Schema 描述
@beta_tool
def create_calendar_event(
    title: str,           # 事件标题
    start: str,           # 开始时间，ISO 8601 格式（如 "2025-01-20T10:00:00"）
    end: str,             # 结束时间，ISO 8601 格式
    attendees: list[str] | None = None,   # 可选：受邀参会者的邮箱地址列表
    recurrence: dict | None = None,       # 可选：重复规则，包含 'frequency'（daily/weekly/monthly）和 'count'
) -> str:
    """Create a calendar event with attendees and optional recurrence.
    创建一个日历事件，可以添加参会者和可选的重复规则。

    Args:
        title: Event title.
        start: Start time in ISO 8601 format.
        end: End time in ISO 8601 format.
        attendees: Email addresses to invite.
        recurrence: Dict with 'frequency' (daily, weekly, monthly) and 'count'.
    """
    # 参数校验：参会者人数不能超过 10 人
    if attendees and len(attendees) > 10:
        raise ValueError("Too many attendees (max 10)")
    # 返回模拟的创建成功结果（实际应用中这里会调用真实的日历 API）
    return json.dumps({"event_id": "evt_123", "status": "created", "title": title})


@beta_tool
def list_calendar_events(date: str) -> str:
    """List all calendar events on a given date.
    列出指定日期的所有日历事件。

    Args:
        date: Date in YYYY-MM-DD format. 日期格式为 YYYY-MM-DD
    """
    # 返回模拟的日历数据（实际应用中这里会查询真实的日历系统）
    return json.dumps({"events": [{"title": "Existing meeting", "start": "14:00", "end": "15:00"}]})


# ==================== 核心调用逻辑 ====================

# 使用 tool_runner 进行工具调用循环
# tool_runner 是 SDK 提供的高级抽象，它会自动处理整个"工具调用循环"：
#   1. 将用户消息发送给 Claude
#   2. 如果 Claude 决定调用某个工具，SDK 自动执行对应的 Python 函数
#   3. 将工具执行结果自动回传给 Claude
#   4. 重复步骤 2-3，直到 Claude 给出最终的文本回复（不再需要调用工具）
#
# .until_done() 表示阻塞等待整个循环完成，返回最终的消息对象；而 L5 中手写 do-while 循环
final_message = client.beta.messages.tool_runner(
    model="claude-opus-4-6",           # 使用的模型
    max_tokens=1024,                          # 最大输出 token 数
    tools=[create_calendar_event, list_calendar_events],  # 注册可用的工具列表
    messages=[
        {
            "role": "user",
            "content": "Check what I have next Monday, then schedule a planning session that avoids any conflicts.",
            # 用户请求：查看下周一的日程，然后安排一个不与现有日程冲突的规划会议
        }
    ],
).until_done()

# ==================== 输出结果 ====================

# 遍历最终回复消息中的所有内容块
# 这里我们只提取并打印文本块的内容
for block in final_message.content:
    if block.type == "text":
        print(block.text)

# ==================== 预期输出 ====================
# Claude 会先调用 list_calendar_events 查询周一日程（发现 14:00-15:00 有会议），
# 然后调用 create_calendar_event 在不冲突的时间段（如 10:00-11:00）创建规划会议，
# 最终返回一个汇总说明，告诉用户日程安排结果。