import json
import os
import urllib.request

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/chat/completions"
HISTORY_FILE = "记忆.json"
FACTS_FILE = "档案.json"
MAX_HISTORY = 30
MAX_PAGE_CHARS = 3000  # 网页内容截断长度，防止撑爆上下文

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
        "name": "fetch_url",
        "description": "抓取一个网页的文本内容（借用用户电脑的网络访问互联网）。用于查资料、看网页。",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "网页地址，如 https://docs.python.org/zh-cn/3/tutorial/index.html"}},
            "required": ["url"]}}},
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

def fetch_url(url):
    # 借用用户电脑的网络抓网页（网课知识：HTTP GET，443 端口）
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="replace")
    return text[:MAX_PAGE_CHARS] + (f"\n[内容过长，已截断到前 {MAX_PAGE_CHARS} 字]" if len(text) > MAX_PAGE_CHARS else "")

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
    if name == "fetch_url":
        try:
            return fetch_url(args["url"])
        except Exception as e:
            return f"[抓取失败] {e}（检查网址是否完整、网络是否可用）"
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
          "1. 短期记忆：对话历史自动保存到 记忆.json（保留最近 30 条）。\n"
          "2. 长期记忆：用户告诉你的长期个人信息必须用 remember_fact 存入档案，问起时用 recall_facts 查询。\n"
          "重要：不要用 write_file 写 记忆.json 或 档案.json（会被护栏拦截）。\n"
          "你还可以用 fetch_url 抓取网页内容来查资料（借用用户电脑的网络）。\n"
          "需要读写文件时使用 read_file / write_file。")

if not API_KEY:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v3.3（能上网了！）启动！exit 退出")
messages = load_json(HISTORY_FILE, [{"role": "system", "content": SYSTEM}])
if len(messages) > 1:
    print(f"[短期记忆已恢复 {len(messages) - 1} 条对话]")
facts = load_json(FACTS_FILE, [])
if facts:
    print(f"[长期档案：{', '.join(facts)}]")

while True:
    user = input("你: ")
    if user == "exit":
        save_json(HISTORY_FILE, messages)
        print("再见！记忆已保存。")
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
                print(f"[AI 调用工具 → {name}({json.dumps(args, ensure_ascii=False)[:80]})]")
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
