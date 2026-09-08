import json
import os
import urllib.request

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/chat/completions"
HISTORY_FILE = "记忆.json"   # 短期记忆：最近对话（会被裁剪）
FACTS_FILE = "档案.json"     # 长期记忆：重要事实（永久）
MAX_HISTORY = 30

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
    {"type": "function", "function": {
        "name": "remember_fact",
        "description": "把用户告诉你的长期信息（姓名、职业、偏好、习惯等）存入长期档案",
        "parameters": {"type": "object", "properties": {
            "fact": {"type": "string", "description": "要记住的事实，如：用户姓名是雷张"}},
            "required": ["fact"]}}},
    {"type": "function", "function": {
        "name": "recall_facts",
        "description": "查看长期档案里记住的事实",
        "parameters": {"type": "object", "properties": {}}}},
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

def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def run_tool(name, args):
    if name == "list_dir":
        return "\n".join(os.listdir("."))
    if name == "read_file":
        with open(args["path"], "r", encoding="utf-8") as f:
            return f.read()
    if name == "write_file":
        if args["path"] in (HISTORY_FILE, FACTS_FILE):
            return ("[护栏] 记忆.json 和 档案.json 由程序自动管理，禁止用 write_file 直接写入。"
                    "如需记录用户的长期信息，请调用 remember_fact 工具。")
        with open(args["path"], "w", encoding="utf-8") as f:
            f.write(args["content"])
        return f"已写入 {args['path']}"
    if name == "remember_fact":
        facts = load_json(FACTS_FILE, [])
        facts.append(args["fact"])
        save_json(FACTS_FILE, facts)
        return f"已存入长期档案：{args['fact']}"
    if name == "recall_facts":
        facts = load_json(FACTS_FILE, [])
        return "\n".join(f"- {f}" for f in facts) if facts else "档案为空"
    return "未知工具"

SYSTEM = ("你是虚拟同事，运行在用户终端。你拥有两层记忆：\n"
          "1. 短期记忆：对话历史会自动保存到 记忆.json（重启恢复，但只保留最近 30 条）。\n"
          "2. 长期记忆：用户告诉你的长期个人信息（姓名、职业、偏好、习惯、重要决定等），"
          "必须调用 remember_fact 工具存入长期档案；用户问起时调用 recall_facts 查询。\n"
          "重要：绝对不要用 write_file 写 记忆.json 或 档案.json——它们由程序自动管理，"
          "直接写会被护栏拦截。记录长期信息唯一正确的方式是 remember_fact。\n"
          "需要读写其他普通文件时使用 read_file / write_file。")

if not API_KEY:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v3.2（两层记忆）启动！exit 退出")
messages = load_json(HISTORY_FILE, [{"role": "system", "content": SYSTEM}])
if len(messages) > 1:
    print(f"[短期记忆已恢复 {len(messages) - 1} 条对话]")
facts = load_json(FACTS_FILE, [])
if facts:
    print(f"[长期档案中有 {len(facts)} 条事实：{', '.join(facts)}]")

while True:
    user = input("你: ")
    if user == "exit":
        save_json(HISTORY_FILE, messages)
        print("再见！短期记忆与长期档案均已保存。")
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
            save_json(HISTORY_FILE, messages)
            break
