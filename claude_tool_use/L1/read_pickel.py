import pickle
import json
import contextlib

# 读取pickle文件
with open('full_response.pkl', 'rb') as f:
    response = pickle.load(f)
    
'''
● Claude API 的 response 格式如下：
  {
    "id": "msg_...",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-4-6",
    "content": [...],
    "stop_reason": "end_turn",
    "stop_sequence": null,
    "usage": {
      "input_tokens": 100,
      "output_tokens": 50,
      "cache_creation_input_tokens": 0,
      "cache_read_input_tokens": 0
    }
  }
'''
with open('response.txt', 'w', encoding='utf-8') as log_file:
    with contextlib.redirect_stdout(log_file):
        # ── 顶层元数据 ──────────────────────────────────────────────
        print("=" * 60)
        print("Response 元数据")
        print("=" * 60)
        print(f"消息 ID     : {response.id}")
        print(f"模型        : {response.model}")
        print(f"角色        : {response.role}")
        print(f"停止原因    : {response.stop_reason}")
        if response.stop_sequence:
            print(f"停止序列    : {response.stop_sequence}")

        # ── 内容块 ──────────────────────────────────────────────────
        print("\n" + "=" * 60)
        print("内容块")
        print("=" * 60)

        for i, block in enumerate(response.content):
            print(f"\n[Block {i}] type={block.type}")

            if block.type == "text":
                print(block.text)

            elif block.type == "server_tool_use":
                # 服务端工具调用（web_search / web_fetch 等）
                print(f"  服务端工具 : {block.name}")
                print(f"  工具 ID    : {block.id}")
                print(f"  输入参数:")
                print(json.dumps(block.input, ensure_ascii=False, indent=4))

            elif block.type == "web_search_tool_result":
                # web_search 结果
                print(f"  对应工具 ID: {block.tool_use_id}")
                if isinstance(block.content, list):
                    for j, item in enumerate(block.content):
                        print(f"\n  [搜索结果 {j+1}]")
                        if hasattr(item, "type") and item.type == "web_search_result":
                            print(f"    标题  : {item.title}")
                            print(f"    URL   : {item.url}")
                            print(f"    页面时间  : {item.page_age or '—'}")
                            # 正文截断展示
                            snippet = (item.encrypted_content or "")[:50] if hasattr(item, "encrypted_content") else "" # 网页加密内容
                            if hasattr(item, "content") and item.content:
                                snippet = item.content[:50]
                            if snippet:
                                print(f"    内容  : {snippet}…")
                        else:
                            print(f"    {item}")
                else:
                    print(f"  内容: {block.content}")

            else:
                # 兜底：打印原始属性
                print(f"  {vars(block)}")

        # ── Token 用量 ───────────────────────────────────────────────
        print("\n" + "=" * 60)
        print("Token 用量")
        print("=" * 60)
        u = response.usage
        print(f"输入 Token                : {u.input_tokens}")
        print(f"输出 Token                : {u.output_tokens}")
        if hasattr(u, "cache_creation_input_tokens") and u.cache_creation_input_tokens:
            print(f"缓存写入 Token            : {u.cache_creation_input_tokens}")
        if hasattr(u, "cache_read_input_tokens") and u.cache_read_input_tokens:
            print(f"缓存命中 Token            : {u.cache_read_input_tokens}")
        if hasattr(u, "server_tool_use") and u.server_tool_use:
            stu = u.server_tool_use
            print(f"Web 搜索请求次数          : {stu.web_search_requests}")