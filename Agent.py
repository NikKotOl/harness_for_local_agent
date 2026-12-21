import json

import httpx


from datetime import datetime
from schemas import ListDirectoryArgs, MultiplyArgs, ReadFileArgs, WriteFileArgs
from pathlib import Path

MAX_ITERATIONS = 20
WORKSPACE = (Path(__file__).parent / "workspace").resolve()


def build_tools(tool_registry: dict) -> list:
    tools = []

    for name, tool in tool_registry.items():
        schema = tool["schema"]

        if schema is not None:
            parameters = schema.model_json_schema()
        else:
            parameters = {
                "type": "object",
                "properties": {},
                "required": [],
            }

        tools.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool["description"],
                    "parameters": parameters,
                },
            }
        )

    return tools


def send_message(messages: list) -> dict:
    response = httpx.post(
        url="http://localhost:47831/v1/chat/completions",
        json={
            "model": "qwen4-35b-a3b-gsq-rco-iq3_xxs",
            "messages": messages,
            "stream": False,
            "tools": tools,
            "reasoning_effort": "none",
        },
        timeout=120,
    )
    print(json.dumps(response.json()["usage"], ensure_ascii=False, indent=4))
    print(json.dumps(response.json()["timings"], ensure_ascii=False, indent=4))
    return response.json()["choices"][0]["message"]


def multiply(a: float, b: float) -> str:
    return str(a * b)


def get_current_time() -> str:
    return datetime.now().strftime("%H:%M:%S")


def get_current_date() -> str:
    return str(datetime.now().date())


def read_file(path: str) -> str:
    file_path = (WORKSPACE / path).resolve()
    if not file_path.is_relative_to(WORKSPACE):
        return "You do not have permission to this directory"
    if not file_path.is_file():
        return "File not exists"
    return file_path.read_text(encoding="utf-8")


def list_directory(path: str = ".") -> list[str]:
    dir_path = (WORKSPACE / path).resolve()
    if not dir_path.is_relative_to(WORKSPACE):
        raise PermissionError("Access denied")
    if not dir_path.is_dir():
        raise FileNotFoundError("Object is not a directory")

    return [item.name for item in dir_path.iterdir()]


def write_file(path: str, content: str) -> str:
    file_path = (WORKSPACE / path).resolve()
    if not file_path.is_relative_to(WORKSPACE):
        raise PermissionError("Access denied")

    file_path.write_text(content, encoding="utf-8")

    return f"Successfully wrote to {path}"


def requires_write_confirmation(path: str, content: str) -> bool:
    file_path = (WORKSPACE / path).resolve()
    if not file_path.is_relative_to(WORKSPACE):
        raise PermissionError("You do not have permission to this directori")
    return file_path.exists()


def delete_file(path: str) -> str:
    file_path = (WORKSPACE / path).resolve()
    if not file_path.is_relative_to(WORKSPACE):
        raise PermissionError("Access denied")
    if not file_path.is_file():
        return "File not exists"

    file_path.unlink()

    return f"File {path} deleted successfully"


tool_registry = {
    "multiply": {
        "function": multiply,
        "description": "Multiplying two numbers",
        "schema": MultiplyArgs,
    },
    "get_current_time": {
        "function": get_current_time,
        "description": "Returns the current local time",
        "schema": None,
    },
    "get_current_date": {
        "function": get_current_date,
        "description": "Returns the current local date",
        "schema": None,
    },
    "read_file": {
        "function": read_file,
        "description": "Read file by path",
        "schema": ReadFileArgs,
    },
    "list_directory": {
        "function": list_directory,
        "description": "Returns list of file/directories names in derectory",
        "schema": ListDirectoryArgs,
    },
    "write_file": {
        "function": write_file,
        "description": "Writing text to the file by path",
        "schema": WriteFileArgs,
        "requires_confirmation": requires_write_confirmation,
    },
    "delete_file": {
        "function": delete_file,
        "description": "Deleting the file by path",
        "schema": ReadFileArgs,
        "requires_confirmation": requires_write_confirmation,
    },
}

tools = build_tools(tool_registry=tool_registry)

system_message = {
    "role": "system",
    "content": "Ты локальный ИИ-ассистент. Отвечай кратко, на русском языке. Не используй Markdown и LaTeX.",
}


try:
    with open("history.json", "r", encoding="utf-8") as file:
        messages = json.load(file)
except FileNotFoundError:
    messages = []

messages.insert(0, system_message)

while True:
    request = input("Вы: ")

    messages.append({"role": "user", "content": request})

    message = send_message(messages)
    messages.append(message)

    iterations = 0

    while message.get("tool_calls", []) and iterations < MAX_ITERATIONS:
        iterations += 1

        for call in message.get("tool_calls", []):
            print(call)
            tool_call_id = call["id"]
            name = call["function"]["name"]
            args = json.loads(call["function"]["arguments"])
            tool = tool_registry.get(name)

            if tool is not None:
                func = tool["function"]
                schema = tool["schema"]
                requires_confirmation = tool.get("requires_confirmation")

                try:
                    if schema is not None:
                        validated_args = schema.model_validate(args)
                        args = validated_args.model_dump()

                    allowed = True

                    if (
                        callable(requires_confirmation)
                        and requires_confirmation(**args)
                    ) or requires_confirmation is True:
                        print(f"Инструмент: {name}")
                        print(f"Аргументы: {args}")

                        confirmation = input("Разрешить выполнение? (y/n): ")
                        allowed = confirmation.strip().lower() == "y"

                    if allowed:
                        print(f"[TOOL CALL] {name}, arguments: {args}")
                        result = func(**args)
                    else:
                        result = "Action denied by user. Do not retry."

                    if not isinstance(result, str):
                        result = json.dumps(result, ensure_ascii=False)

                except Exception as e:
                    result = f"Tool execution error: {e}"
                    print(result)
            else:
                result = f"Tool '{name}' not found"

            messages.append(
                {"role": "tool", "tool_call_id": tool_call_id, "content": result}
            )

        message = send_message(messages)
        messages.append(message)

    if message.get("tool_calls", []):
        print("ИИ: Не удалось завершить задачу. Достигнут лимит итераций.")
    else:
        print("ИИ:", message["content"])
