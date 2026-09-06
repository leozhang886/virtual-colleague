import json
import os
import urllib.request

def chat(api_key, messages):
    url = "https://api.deepseek.com/chat/completions"
    body = json.dumps({"model": "deepseek-chat", "messages": messages}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + api_key})
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]

def read_file(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def list_dir():
    return "\n".join(os.listdir("."))

SYSTEM = """你是"虚拟同事"，一个运行在用户电脑终端里的 AI 助手，拥有两个本地工具：
1. list_dir：查看当前文件夹里有哪些文件。用法：输出一行 TOOL_LIST
2. read_file：读取文件内容。用法：输出一行 TOOL_READ:文件名
规则：
- 当用户让你查看/读取文件、但你没把握文件名时：先调用 list_dir 看看有哪些文件。
- 每次只输出一个 TOOL_ 指令，收到工具结果后再继续。
- 收到[工具错误]时，根据提示的文件列表重新选一个文件名，不要重复同一个错误。
- 绝对不要说自己没有访问文件的能力。
- 示例：用户"看看我的笔记" → 你输出 TOOL_LIST → 看到列表 → 你输出 TOOL_READ:我的学习笔记.txt"""

api_key = os.environ.get("DEEPSEEK_API_KEY", "")
if not api_key:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v2.1 启动！（工具：列目录/读文件，AI 自主调用+防死循环；exit 退出）")
messages = [{"role": "system", "content": SYSTEM}]

while True:
    user = input("你: ")
    if user == "exit":
        break
    messages.append({"role": "user", "content": user})

    tool_calls = 0
    while True:
        reply = chat(api_key, messages)

        if reply.startswith("TOOL_LIST"):
            print("[AI 自主调用 → 列目录]")
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "system", "content": f"[工具结果] 当前文件夹文件：\n{list_dir()}"})

        elif reply.startswith("TOOL_READ:"):
            path = reply[len("TOOL_READ:"):].strip()
            print(f"[AI 自主调用 → 读 {path}]")
            messages.append({"role": "assistant", "content": reply})
            try:
                content = read_file(path)
                messages.append({"role": "system", "content": f"[工具结果] {path} 内容：\n{content}"})
            except Exception:
                # 修坑2：错误反馈带上文件列表，AI 才能自我纠正
                messages.append({"role": "system", "content":
                    f"[工具错误] 无法读取 {path}。当前文件夹的文件有：\n{list_dir()}\n请从中选择合适的文件名重试。"})

        else:
            messages.append({"role": "assistant", "content": reply})
            print("AI:", reply)
            break

        # 修坑3：工具调用上限，防死循环
        tool_calls += 1
        if tool_calls >= 5:
            print("[已达到工具调用上限，停止本轮]")
            break
