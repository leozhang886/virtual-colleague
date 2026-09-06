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

SYSTEM = """你是"虚拟同事"，一个运行在用户电脑终端里的 AI 助手。你拥有读取本地文件的能力。
工具规则：
- 当用户让你查看、读取、总结某个文件时，你的回复必须以一行 TOOL_READ:文件路径 开头，除此之外不要多说。
- 收到文件内容后，你再正常回答用户的问题。
示例：
用户：看看我的笔记写了什么
你：TOOL_READ:我的学习笔记.txt

绝对不要说自己没有访问文件的能力——你有。"""

api_key = os.environ.get("DEEPSEEK_API_KEY", "")
if not api_key:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v2 概念版启动！（AI 自主决定调工具；exit 退出）")
messages = [{"role": "system", "content": SYSTEM}]

while True:
    user = input("你: ")
    if user == "exit":
        break
    messages.append({"role": "user", "content": user})

    while True:
        reply = chat(api_key, messages)
        if reply.startswith("TOOL_READ:"):
            path = reply[len("TOOL_READ:"):].strip()
            print(f"[AI 自主调用工具 → 读 {path}]")
            try:
                content = read_file(path)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "system", "content": f"[工具结果] {path} 的内容：\n{content}"})
            except Exception as e:
                messages.append({"role": "system", "content": f"[工具错误] {e}"})
        else:
            messages.append({"role": "assistant", "content": reply})
            print("AI:", reply)
            break
