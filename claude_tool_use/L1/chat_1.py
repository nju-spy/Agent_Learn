import anthropic
import pickle

client = anthropic.Anthropic()

response = client.messages.create(
    model="claude-opus-4-7",
    max_tokens=1024,
    tools=[{"type": "web_search_20260209", "name": "web_search"}],
    messages=[{"role": "user", "content": "What's the latest on the Mars rover?"}],
)

# 直接保存整个response对象
with open('full_response.pkl', 'wb') as f:
    pickle.dump(response, f)