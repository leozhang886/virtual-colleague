import json
import os
import urllib.request

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/chat/completions"
MEMORY_FILE = "记忆.json"
MAX_HISTORY = 30  # 记忆管理：最多保留最近 30 条（防止无限膨胀）

TOOLS = [
    {"type": "function", "function": {
        "name": "list_dir",
        "description": "查看当前文件夹里的文件列表",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "读取文件内容",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string", "description": "文件名"}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "write_file",
        "description": "把内容写入文件（会覆盖已有内容）",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string", "description": "文件名"},
            "content": {"type": "string", "description": "要写入的内容"}},
            "required": ["path", "content"]}}},
]

def call_api(messages):
    body = json.dumps({
        "model": "deepseek-chat",
        "messages": messages,
        "tools": TOOLS,
    }).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + API_KEY})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))

def run_tool(name, args):
    if name == "list_dir":
        return "\n".join(os.listdir("."))
    if name == "read_file":
        with open(args["path"], "r", encoding="utf-8") as f:
            return f.read()
    if name == "write_file":
        with open(args["path"], "w", encoding="utf-8") as f:
            f.write(args["content"])
        return f"已写入 {args['path']}"
    return "未知工具"

def load_memory():
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return [{"role": "system", "content": "你是虚拟同事，运行在用户终端，可读写本地文件。你有长期记忆：每次对话都会存进 记忆.json，下次启动会恢复。需要时使用工具。"}]

def save_memory(messages):
    if len(messages) > MAX_HISTORY:
        messages = [messages[0]] + messages[-(MAX_HISTORY - 1):]  # 保留 system + 最近 N-1 条
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)

if not API_KEY:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v3.1（记忆持久化）启动！exit 退出（对话会存进 记忆.json）")
messages = load_memory()
if len(messages) > 1:
    print(f"[已恢复 {len(messages) - 1} 条历史记忆]")

while True:
    user = input("你: ")
    if user == "exit":
        save_memory(messages)
        print("记忆已保存，再见！")
        break
    messages.append({"role": "user", "content": user})

    tool_calls = 0
    while True:
        data = call_api(messages)
        msg = data["choices"][0]["message"]

        if msg.get("tool_calls"):
            messages.append(msg)
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except Exception:
                    args = {}
                print(f"[AI 调用工具 → {name}({json.dumps(args, ensure_ascii=False)})]")
                result = run_tool(name, args)
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
            tool_calls += 1
            if tool_calls >= 8:
                print("[达到工具调用上限，停止本轮]")
                break
        else:
            messages.append({"role": "assistant", "content": msg["content"]})
            print("AI:", msg["content"])
            save_memory(messages)  # 每轮回答完就存一次记忆
            break
