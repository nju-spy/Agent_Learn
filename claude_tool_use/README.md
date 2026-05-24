[教程来源claude/docs/tool-use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)

## 教程结构

### L1 — API 响应结构解析

调用带有服务端工具（`web_search_20260209`）的 API，保存原始响应并深入分析其结构。

重点：
- response 的顶层字段（`id`、`stop_reason`、`usage` 等）
- `content` 数组中的 4 种 block 类型：`text`、`server_tool_use`、`web_search_tool_result`、`code_execution_tool_result`
- PTC（程序化工具调用）链路：Claude 先写代码，代码内部再调用 `web_search`
- 搜索结果的 `content` 字段是加密封装，不可直接阅读

---

### L2 — 单工具单轮对话

客户端工具调用的最基础形态，手动完成"两次 API 调用"的完整流程。
第一步，给工具，返回查工具的请求；第二步，结合工具调用，输出最终结果。

重点：
- 用 `input_schema`（JSON Schema）定义工具参数（含嵌套对象、数组、枚举）
- `tool_choice: auto` 让 Claude 自主决定是否调用工具
- 第一次调用 → `stop_reason == "tool_use"` → 执行工具 → 第二次调用（附 `tool_result`）
- `tool_result` 必须通过 `tool_use_id` 与对应请求配对

---

### L3 — 智能体循环（Agentic Loop）

将 L2 的"两次调用"推广为任意**多轮的 while 循环**，支持多步任务。

重点：
- `while response.stop_reason == "tool_use"` 驱动循环
- 每轮将 assistant 响应 + `tool_result` 追加进 `messages`，维护完整对话历史
- `disable_parallel_tool_use: True` 保证每轮只处理一个工具请求，逻辑最简单
- 循环结束条件：`stop_reason == "end_turn"`

---

### L4 — 多工具 + 并行调用

在 L3 基础上支持多个工具定义，并允许 Claude 在单次响应中同时发起多个工具调用。

重点：
- 工具注册表扩展：同时注册 `create_calendar_event` 和 `list_calendar_events`
- 去掉 `disable_parallel_tool_use`，Claude 可以并行调用多个工具
- 循环内改为遍历 `response.content` 中**所有** `tool_use` 块，收集成列表统一返回
- 多个 `tool_result` 放在**同一条** user 消息里发回

---

### L5 — 错误处理

在 L4 循环内加入 `try/except`，将工具执行失败的信息优雅地传回给 Claude。

重点：
- 工具函数内加业务校验（参会人数 > 10 抛出异常）
- 捕获异常后返回带 `"is_error": True` 的 `tool_result`，而非让程序崩溃
- Claude 收到错误后会自主决策：重试、调整参数、或向用户请求澄清
- 错误信息要有意义，帮助 Claude 理解问题所在

---

### L6 — Tool Runner SDK 抽象

用 SDK 提供的高级封装替代手写的循环、JSON Schema 和错误处理，代码量从 ~80 行降至 ~30 行。

重点：
- `@beta_tool` 装饰器：从函数签名和 docstring 自动生成 JSON Schema，无需手写
- `client.beta.messages.tool_runner(...).until_done()` 一行完成整个智能体循环
- SDK 内部自动处理：消息历史维护、工具分发、错误捕获、多轮调用
- 与 L2-L5 的手写实现等价，是生产代码的推荐写法