import json
import os
import re
import subprocess
import urllib.parse
import urllib.request

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/chat/completions"
HISTORY_FILE = "记忆.json"   # 短期记忆：对话历史
FACTS_FILE = "档案.json"     # 长期记忆：重要事实
MAX_HISTORY = 30
MAX_PAGE_CHARS = 3000
MAX_MAIN_CALLS = 8          # 主 agent 每轮最多工具调用次数
MAX_WORKER_CALLS = 6        # 子 agent 每轮最多工具调用次数

DANGEROUS = ["format ", "shutdown", "rd /s", "rm -rf", "del /s", "del /q", "rmdir /s", "Remove-Item -Recurse"]

# ---------- 工具清单 ----------
def tool(name, desc, props, required=None):
    t = {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props}}
    }
    if required:
        t["function"]["parameters"]["required"] = required
    return t

BASE_TOOLS = [
    tool("list_dir", "查看当前文件夹里的文件列表", {}),
    tool("read_file", "读取文件内容", {"path": {"type": "string", "description": "文件名"}}, ["path"]),
    tool("write_file", "把内容写入文件（会覆盖已有内容）",
         {"path": {"type": "string", "description": "文件名"},
          "content": {"type": "string", "description": "要写入的内容"}}, ["path", "content"]),
    tool("fetch_url", "抓取一个网页的文本内容（借用用户电脑的网络访问互联网）",
         {"url": {"type": "string", "description": "网页地址"}}, ["url"]),
    tool("search_web", "搜索互联网（实验版，基于 Bing）。返回若干条标题和链接。",
         {"query": {"type": "string", "description": "搜索关键词"}}, ["query"]),
    tool("run_command", "在用户电脑终端执行一条 PowerShell 命令（查看类）。执行前会请求用户确认。",
         {"command": {"type": "string", "description": "要执行的 PowerShell 命令"}}, ["command"]),
]

MAIN_TOOLS = BASE_TOOLS + [
    tool("remember_fact", "把用户告诉你的长期信息（姓名、职业、偏好、习惯等）存入长期档案",
         {"fact": {"type": "string", "description": "要记住的事实"}}, ["fact"]),
    tool("recall_facts", "查看长期档案里记住的事实", {}),
    tool("delegate", "把子任务派给一个独立的子 agent（全新上下文，带文件/上网工具），完成后自动返回结果。适合可拆分的独立工作。",
         {"task": {"type": "string", "description": "交给子 agent 的任务描述"}}, ["task"]),
]
WORKER_TOOLS = BASE_TOOLS  # 子 agent 不带记忆工具，避免污染主档案

# ---------- 网络 / 系统 ----------
def call_api(messages, tools=None):
    body_obj = {"model": "deepseek-chat", "messages": messages}
    if tools:
        body_obj["tools"] = tools
    body = json.dumps(body_obj).encode("utf-8")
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

# ---------- 工具实现 ----------
def fetch_url(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="replace")
    return text[:MAX_PAGE_CHARS] + ("\n[内容过长已截断]" if len(text) > MAX_PAGE_CHARS else "")

def search_web(query):
    url = "https://cn.bing.com/search?q=" + urllib.parse.quote(query) + "&setlang=zh-hans&count=10"
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="replace")
    results = []
    for m in re.finditer(r'<h2><a href="([^"]+)"[^>]*>(.*?)</a></h2>', html, re.S):
        title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        results.append(f"- {title}\n  {m.group(1)}")
    return "\n".join(results[:5]) if results else "[未解析到结果]"

def run_command(cmd):
    low = cmd.lower()
    if any(b in low for b in DANGEROUS):
        return f"[护栏] 命令含危险操作，已拦截：{cmd}"
    print(f"  ⚠️ AI 想执行命令：{cmd}")
    ok = input("  允许执行吗？(y/N): ").strip().lower() in ("y", "yes")
    if not ok:
        return "[已取消]"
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

def dispatch(name, args):
    if name == "list_dir":
        return "\n".join(os.listdir("."))
    if name == "read_file":
        with open(args["path"], "r", encoding="utf-8") as f:
            return f.read()
    if name == "write_file":
        if args["path"] in (HISTORY_FILE, FACTS_FILE):
            return "[护栏] 记忆/档案文件由程序管理，禁止直接写。长期信息请用 remember_fact。"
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
            return f"[搜索失败] {e}"
    if name == "run_command":
        return run_command(args.get("command", ""))
    if name == "remember_fact":
        facts = load_json(FACTS_FILE, [])
        facts.append(args["fact"])
        save_json(FACTS_FILE, facts)
        return f"已存入长期档案：{args['fact']}"
    if name == "recall_facts":
        facts = load_json(FACTS_FILE, [])
        return "\n".join(f"- {f}" for f in facts) if facts else "档案为空"
    if name == "delegate":
        return delegate(args.get("task", ""))
    return "未知工具"

# ---------- agent 核心：通用工具循环（主 agent 和子 agent 共用） ----------
def agent_loop(messages, tools, max_calls):
    for _ in range(max_calls):
        data = call_api(messages, tools)
        msg = data["choices"][0]["message"]
        if msg.get("tool_calls"):
            messages.append(msg)
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except Exception:
                    args = {}
                print(f"  [工具 → {name}({json.dumps(args, ensure_ascii=False)[:60]})]")
                result = dispatch(name, args)
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
        else:
            messages.append(msg)
            return msg["content"]
    return "[达到工具调用上限]"

def delegate(task):
    worker_messages = [
        {"role": "system", "content": "你是虚拟同事派出的子 agent：独立上下文，带文件/上网/命令工具，没有主对话记忆。"
                                       "专注完成交给你的任务，能用工具就用工具，完成后直接输出最终结果，不要解释过程。"},
        {"role": "user", "content": task},
    ]
    print("  [派出子 agent 执行任务...]")
    result = agent_loop(worker_messages, WORKER_TOOLS, MAX_WORKER_CALLS)
    return f"[子 agent 结果] {result}"

# ---------- 主程序 ----------
if not API_KEY:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

SYSTEM = ("你是虚拟同事 v4.0（完整版），运行在用户终端。能力总览：\n"
          "- 记忆：对话自动存 记忆.json；长期信息用 remember_fact 存档案、recall_facts 查询。\n"
          "- 文件：list_dir / read_file / write_file（写不了记忆/档案文件）。\n"
          "- 网络：fetch_url 抓网页、search_web 搜索。\n"
          "- 命令：run_command（会请求用户确认）。\n"
          "- 子任务：delegate 可把独立子任务派给子 agent。\n"
          "接到请求时自主判断用哪个工具，必要时组合多步完成。")

print("🤖 虚拟同事 v4.0 完整版启动！exit 退出")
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
    if len(messages) > MAX_HISTORY:
        messages = [messages[0]] + messages[-(MAX_HISTORY - 1):]
    reply = agent_loop(messages, MAIN_TOOLS, MAX_MAIN_CALLS)
    print("AI:", reply)
    save_json(HISTORY_FILE, messages)
