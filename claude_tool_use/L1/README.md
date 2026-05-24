# Claude API Response 解析

基于 `chat.py` 实际运行产生的 `full_response.pkl` 进行分析。

---

## 一、请求概览

```python
response = client.messages.create(
    model="claude-opus-4-7",
    max_tokens=1024,
    tools=[{"type": "web_search_20260209", "name": "web_search"}],
    messages=[{"role": "user", "content": "What's the latest on the Mars rover?"}],
)
```

声明了 `web_search_20260209` 服务端工具，Claude 可以自主决定何时调用。

---

## 二、顶层结构

| 字段 | 值 | 说明 |
|---|---|---|
| `id` | `msg_01F34ZxRPUVUTA6guX9tTxbj` | 消息唯一 ID |
| `model` | `claude-opus-4-7` | 使用的模型 |
| `role` | `assistant` | 固定为 assistant |
| `stop_reason` | `end_turn` | 正常结束 |
| `content` | `list[Block]` | 内容块列表，见下节 |
| `usage` | `Usage` | Token 用量，见第五节 |

---

## 三、content 块详解

本次响应共 28 个 block，涉及 4 种类型：

### 3.1 text（普通文本）

```
[Block 0]  "I'll search for the latest news on Mars rovers for you."
[Block 9]  "Here's the latest on NASA's Mars rovers: ..."
[Block 10~27]  正文内容（多段）
```

**注意**：一次响应中可能出现多个 `text` block。这是因为 Claude 在服务端工具调用的前后分段输出，并非每个 block 都是独立的句子，实际使用时应将所有 `text` block 拼接后再处理。

---

### 3.2 server_tool_use（服务端工具调用）

Claude 调用服务端工具时产生此类型，字段如下：

| 字段 | 说明 |
|---|---|
| `name` | 工具名，如 `code_execution`、`web_search` |
| `id` | 工具调用 ID（`srvtoolu_` 前缀） |
| `input` | 工具入参（dict） |

本次响应共出现 4 次 `server_tool_use`：

```
[Block 1]  code_execution  → 编写并执行 Python 代码（内含 web_search 调用）
[Block 2]  web_search      → 实际执行搜索："latest Mars rover news today"
[Block 5]  code_execution  → 第二次执行 Python 代码
[Block 6]  web_search      → 实际执行搜索："Curiosity rover stuck rock drill arm Mars 2026"
```

#### 调用链路（PTC 模式）

使用 `web_search_20260209` 工具时，Claude 实际采用**程序化工具调用（Programmatic Tool Calling）**：

```
Claude
 └─ server_tool_use: code_execution   ← Claude 先写代码
     └─ (代码内部) await web_search() ← 代码中调用 web_search
         └─ server_tool_use: web_search   ← 真正的搜索请求
             └─ web_search_tool_result    ← 搜索结果返回给代码
         └─ code_execution_tool_result    ← 代码执行结果（通常为空）
```

`code_execution` 的入参示例：

```python
# Block 1 的 input["code"]
import json
result = await web_search({"query": "latest Mars rover news today"})
parsed = json.loads(result) if isinstance(result, str) else result
for r in parsed[:8]:
    if r.get("type") == "web_search_result":
        print(r.get("title"))
        print(r.get("url"))
        print(r.get("page_age"))
        print(r.get("content", "")[:300])
        print("---")
```

---

### 3.3 web_search_tool_result（搜索结果）

```
[Block 3]  对应 srvtoolu_01ShCgVJH8L3Tr45EX14EkfG（第一次搜索，9 条结果）
[Block 7]  对应 srvtoolu_01Gyqu6tPiVpfgHMNAuRRH5W（第二次搜索，10 条结果）
```

每条搜索结果（`web_search_result` item）的字段：

| 字段 | 说明 | 示例 |
|---|---|---|
| `type` | 固定为 `web_search_result` | — |
| `title` | 页面标题 | `"NASA's Curiosity rover accidentally pulled a rock..."` |
| `url` | 页面链接 | `"https://www.sciencedaily.com/..."` |
| `page_age` | 页面发布/更新时间 | `"16 hours ago"` / `"September 10, 2025"` / `—` |
| `content` | 页面正文（**编码形式**，见下方说明） | `EuQeC...` |

#### 关于 `content` 字段

`content` 字段的值是经过编码（base64-like）的页面内容，**并非可直接阅读的纯文本**，例如：

```
EuQeCioIEBgCIiRlMGNlNDZhNC0xYjEwLTRkZTUtYTQxMS1kMD…
```

这是 Anthropic 服务端对原始页面内容的加密封装，仅供 Claude 模型在推理时解读，不面向用户直接展示。若需要看到原始摘要，应通过 Claude 的文本输出获取，而非直接解析此字段。

---

### 3.4 code_execution_tool_result（代码执行结果）

```
[Block 4]  {'citations': None, 'text': None, 'type': 'code_execution_tool_result'}
[Block 8]  {'citations': None, 'text': None, 'type': 'code_execution_tool_result'}
```

在 PTC 模式下，`web_search` 的实际输出已在代码内部被消费（打印到 stdout），因此返回给 Claude 上下文的 `code_execution_tool_result` 通常为空（`text: None`）。

---

## 四、完整 Block 序列

```
Block 0   text                     → 开场白
Block 1   server_tool_use          → code_execution（第一段搜索代码）
Block 2   server_tool_use          → web_search（查询1）
Block 3   web_search_tool_result   → 查询1结果（9条）
Block 4   code_execution_tool_result → 空
Block 5   server_tool_use          → code_execution（第二段搜索代码）
Block 6   server_tool_use          → web_search（查询2）
Block 7   web_search_tool_result   → 查询2结果（10条）
Block 8   code_execution_tool_result → 空
Block 9~27 text（×19）             → 最终回答正文
```

---

## 五、Token 用量

| 字段 | 值 | 说明 |
|---|---|---|
| `input_tokens` | 24,269 | 输入消耗（含工具结果回填） |
| `output_tokens` | 1,344 | 输出消耗 |
| `server_tool_use.web_search_requests` | 2 | 实际发起的搜索次数 |

输入 token 偏高（24K）是因为两次搜索的结果（共 19 条）被完整回填进上下文，供 Claude 推理使用。
