import json
import os
import urllib.request

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/chat/completions"

# 结构化工具清单：AI 只能从这里选，不能自创格式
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

if not API_KEY:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v3（真 function calling）启动！exit 退出")
messages = [{"role": "system", "content": "你是虚拟同事，运行在用户终端，可读写本地文件。需要时使用工具，工具结果会以[工具结果]形式返回。"}]

while True:
    user = input("你: ")
    if user == "exit":
        break
    messages.append({"role": "user", "content": user})

    tool_calls = 0
    while True:
        data = call_api(messages)
        msg = data["choices"][0]["message"]

        if msg.get("tool_calls"):
            messages.append(msg)  # 协议要求：带 tool_calls 的助手消息要入历史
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
            break
