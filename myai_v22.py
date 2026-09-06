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

def write_file(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

def list_dir():
    return "\n".join(os.listdir("."))

SYSTEM = """你是"虚拟同事"，一个运行在用户电脑终端里的 AI 助手，拥有三个本地工具：
1. list_dir：查看当前文件夹有哪些文件。用法：输出一行 TOOL_LIST
2. read_file：读取文件内容。用法：输出一行 TOOL_READ:文件名
3. write_file：把内容写入文件。用法：先输出一行 TOOL_WRITE:文件名，接着输出内容行，最后一行写 END_WRITE
规则：
- 用户让你查看/读取文件而你不确定文件名时，先 TOOL_LIST。
- 用户让你记录/保存/写入内容时，用 TOOL_WRITE。
- 每次只输出一个 TOOL_ 指令，收到工具结果后再继续。
- 收到[工具错误]时，根据文件列表修正后重试，不要重复同一个错误。
- 不要说自己没有能力。"""

api_key = os.environ.get("DEEPSEEK_API_KEY", "")
if not api_key:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v2.2 启动！（工具：列目录/读文件/写文件，AI 全自主；exit 退出）")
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
            messages.append({"role": "system", "content": f"[工具结果] 文件列表：\n{list_dir()}"})

        elif reply.startswith("TOOL_READ:"):
            path = reply[len("TOOL_READ:"):].strip()
            print(f"[AI 自主调用 → 读 {path}]")
            messages.append({"role": "assistant", "content": reply})
            try:
                content = read_file(path)
                messages.append({"role": "system", "content": f"[工具结果] {path} 内容：\n{content}"})
            except Exception:
                messages.append({"role": "system", "content":
                    f"[工具错误] 无法读取 {path}。可用文件：\n{list_dir()}"})

        elif reply.startswith("TOOL_WRITE:"):
            lines = reply.splitlines()
            path = lines[0][len("TOOL_WRITE:"):].strip()
            content = "\n".join(l for l in lines[1:] if l.strip() != "END_WRITE")
            print(f"[AI 自主调用 → 写入 {path}]")
            messages.append({"role": "assistant", "content": reply})
            try:
                write_file(path, content)
                messages.append({"role": "system", "content": f"[工具结果] 已写入 {path}：\n{content}"})
            except Exception as e:
                messages.append({"role": "system", "content": f"[工具错误] 写入失败：{e}"})

        else:
            messages.append({"role": "assistant", "content": reply})
            print("AI:", reply)
            break

        tool_calls += 1
        if tool_calls >= 5:
            print("[已达到工具调用上限，停止本轮]")
            break
