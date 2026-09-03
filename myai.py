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

api_key = os.environ.get("DEEPSEEK_API_KEY", "")
if not api_key:
    print("请先设置环境变量 DEEPSEEK_API_KEY")
    exit()

print("虚拟同事 v1.5 启动！（工具：读文件/写文件；exit 退出）")
messages = [{"role": "system", "content": "你是一个乐于助人的助手"}]

while True:
    user = input("你: ")
    if user == "exit":
        break

    if user.startswith("读文件"):
        path = user[len("读文件"):].strip()
        try:
            content = read_file(path)
            messages.append({"role": "system", "content": f"用户让你读的文件 {path} 的内容如下：\n{content}"})
            print(f"[已读取 {path}，共 {len(content)} 字。现在可以问我关于它的问题]")
        except Exception as e:
            print(f"[读文件失败: {e}]")
        continue

    if user.startswith("写文件"):
        path = user[len("写文件"):].strip()
        print("请输入要写入的内容（输入 END 单独一行结束）：")
        lines = []
        while True:
            line = input("> ")
            if line == "END":
                break
            lines.append(line)
        content = "\n".join(lines)
        try:
            write_file(path, content)
            messages.append({"role": "system", "content": f"你刚刚把以下内容写入了文件 {path}：\n{content}"})
            print(f"[已写入 {path}]")
        except Exception as e:
            print(f"[写文件失败: {e}]")
        continue

    messages.append({"role": "user", "content": user})
    answer = chat(api_key, messages)
    messages.append({"role": "assistant", "content": answer})  # 记忆补全：记住自己的回答
    print("AI:", answer)