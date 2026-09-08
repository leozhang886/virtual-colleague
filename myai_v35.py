import json
import os
import subprocess
import urllib.request

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/chat/completions"
HISTORY_FILE = "记忆.json"
FACTS_FILE = "档案.json"
MAX_HISTORY = 30
MAX_PAGE_CHARS = 3000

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
        "description": "抓取一个网页的文本内容（借用用户电脑的网络访问互联网）",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "网页地址"}},
            "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "run_command",
        "description": "在用户电脑的终端执行一条 PowerShell 命令（查看类命令，如 Get-Date、Get-Process、dir）。执行前会请求用户确认。",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string", "description": "要执行的 PowerShell 命令"}},
            "required": ["command"]}}},
    {"type": "function", "function": {
        "name": "search_web",
        "description": "搜索互联网（实验版，基于 Bing）。返回若干条标题和链接。适合查资料、找教程。",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "搜索关键词"}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "ask_worker",
        "description": "把子任务派给一个独立助手（全新上下文）处理并返回结果。适合委托一个独立的小任务（如解释概念、写一段文字）。",
        "parameters": {"type": "object", "properties": {
            "task": {"type": "string", "description": "交给助手的任务描述"}},
            "required": ["task"]}}},
    {"type": "function", "function": {
        "name": "remember_fact",
        "description": "把用户告诉你的长期信息（姓名、职业、偏好、习惯等）存入长期档案",
        "parameters": {"type": "object", "properties": {
            "fact": {"type": "string", "description": "要记住的事实"}},
            "required": ["fact"]}}},
    {"type": "function", "function": {
        "name": "recall_facts",
        "description": "查看长期档案里记住的事实",
        "parameters": {"type": "object", "properties": {}}}},
]

DANGEROUS = ["format ", "shutdown", "rd /s", "rm -rf", "del /s", "del /q", "rmdir /s", "Remove-Item -Recurse"]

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
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="replace")
    return text[:MAX_PAGE_CHARS] + (f"\n[内容过长，已截断]" if len(text) > MAX_PAGE_CHARS else "")

def run_command(cmd):
    low = cmd.lower()
    if any(b in low for b in DANGEROUS):
        return f"[护栏] 命令含危险操作，已拦截：{cmd}"
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=20,
                           encoding="utf-8", errors="replace")
        out = (r.stdout or "")[:2000]
        err = (r.stderr or "")[:500]
        return (f"退出码: {r.returncode}\n输出:\n{out}" + (f"\n错误:\n{err}" if err else ""))
    except subprocess.TimeoutExpired:
        return "[超时] 命令 20 秒未完成，已终止"
    except Exception as e:
        return f"[执行失败] {e}"

def search_web(query):
    # 实验版搜索：请求 Bing 结果页并提取标题+链接（可能不稳定，失败会优雅降级）
    import re
    import urllib.parse
    url = "https://cn.bing.com/search?q=" + urllib.parse.quote(query) + "&setlang=zh-hans&count=10"
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="replace")
    results = []
    for m in re.finditer(r'<h2><a href="([^"]+)"[^>]*>(.*?)</a></h2>', html, re.S):
        title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        results.append(f"- {title}\n  {m.group(1)}")
    return "\n".join(results[:5]) if results else "[未解析到结果，可改用 fetch_url 直接抓网址]"

def ask_worker(task):
    # 迷你子任务：独立上下文的新助手，单轮回答后返回结果
    worker_messages = [
        {"role": "system", "content": "你是虚拟同事派出的独立助手，没有主对话的记忆。只输出任务要求的最终结果，不要废话。"},
        {"role": "user", "content": task},
    ]
    data = call_api(worker_messages)
    return data["choices"][0]["message"]["content"]

def run_tool(name, args):
    if name == "list_dir":
        return "\n".join(os.listdir("."))
    if name == "read_file":
        with open(args["path"], "r", encoding="utf-8") as f:
            return f.read()
    if name == "write_file":
        if args["path"] in (HISTORY_FILE, FACTS_FILE):
            return ("[护栏] 记忆.json 和 档案.json 由程序自动管理，禁止直接写入。"
                    "如需记录长期信息请调用 remember_fact。")
        with open(args["path"], "w", encoding="utf-8") as f:
            f.write(args["content"])
        return f"已写入 {args['path']}"
    if name == "fetch_url":
        try:
            return fetch_url(args["url"])
        except Exception as e:
            return f"[抓取失败] {e}"
    if name == "search_web":
        try:
            return search_web(args.get("query", ""))
        except Exception as e:
            return f"[搜索失败] {e}（可改用 fetch_url 直接抓网址）"
    if name == "ask_worker":
        try:
            return ask_worker(args.get("task", ""))
        except Exception as e:
            return f"[子任务失败] {e}"
    if name == "remember_fact":
        facts = load_json(FACTS_FILE, [])
        facts.append(args["fact"])
        save_json(FACTS_FILE, facts)
        return f"已存入长期档案：{args['fact']}"
    if name == "recall_facts":
        facts = load_json(FACTS_FILE, [])
        return "\n".join(f"- {f}" for f in facts) if facts else "档案为空"
    return "未知工具"

SYSTEM = ("你是虚拟同事，运行在用户终端。能力：\n"
          "- 两层记忆：对话自动存 记忆.json；长期信息用 remember_fact 存档案，recall_facts 查询。\n"
          "- 文件工具：list_dir / read_file / write_file（写不了 记忆.json 和 档案.json，会被护栏拦）。\n"
          "- fetch_url：抓网页查资料。\n"
          "- run_command：执行 PowerShell 命令（查看类，如 Get-Date / Get-Process）。执行前用户会确认。\n"
          "需要时自主选择工具。")

if not API_KEY:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v3.4（能跑命令了！）启动！exit 退出")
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

                if name == "run_command":
                    cmd = args.get("command", "")
                    print(f"  ⚠️ AI 想执行命令：{cmd}")
                    ok = input("  允许执行吗？(y/N): ").strip().lower() in ("y", "yes")
                    result = run_command(cmd) if ok else "[已取消] 用户拒绝了命令执行"
                else:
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
