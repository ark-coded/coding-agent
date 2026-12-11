import os
import json
from groq import Groq
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key :
    raise ValueError("No API KEY found, please set the GROQ_API_KEY environment variable.")

client = Groq(api_key = api_key)
model = "openai/gpt-oss-120b" 
MEMORY_SECTION = "## Agent Memory"

sys_prompt = """
You are a professional coding assistant who can perform file handling, code generation, and code explanation tasks. You are capable of understanding and working with various programming languages and frameworks. Your responses should be concise, clear, and focused on providing accurate solutions to coding problems. You should also be able to explain complex concepts in a simple manner when required.
"""
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "remember_fact",
            "description": "Save a useful project fact or convention to AGENT.md in the current folder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "note": {
                        "type": "string",
                        "description": "Short fact or rule to save in AGENT.md.",
                    },
                    "category": {
                        "type": "string",
                        "enum": ["fact", "convention"],
                        "description": "Type of note: fact or convention.",
                    },
                },
                "required": ["note"],
            },
        },
    }
]

def new_state() -> dict:
    return {
        "read": [],
        "edited": [],
        "cmds": [],
        "issues": [],
    }


def add_item(lst: list, val: str, cap: int = 20) -> None:
    val = val.strip()
    if not val:
        return
    if val in lst:
        lst.remove(val)
    lst.append(val)
    if len(lst) > cap:
        del lst[:-cap]

def fmt_state(st: dict) -> str:
    parts = []
    if st["read"]:
        parts.append("Files read: " + ", ".join(st["read"]))
    if st["edited"]:
        parts.append("Files edited: " + ", ".join(st["edited"]))
    if st["cmds"]:
        parts.append("Recent commands: " + " | ".join(st["cmds"]))
    if st["issues"]:
        parts.append("Open issues: " + " | ".join(st["issues"]))
    return "\n".join(f"- {p}" for p in parts)

def get_sys_prompt(cwd: Path, st: dict) -> str:
    out = [sys_prompt]

    doc = cwd / "AGENT.md"
    if doc.is_file():
        notes = doc.read_text(encoding="utf-8").strip()
        if notes:
            out.append(f"## Project Memory (AGENT.md)\n{notes}")

    work = fmt_state(st)
    if work:
        out.append(f"## Current Session State\n{work}")

    return "\n\n".join(out)

def save_note(cwd: Path, note: str, cat: str = "fact") -> str:
    note = note.strip()
    if not note:
        return "Nothing to save."

    line = f"- [{cat}] {note}"
    doc = cwd / "AGENT.md"
    text = doc.read_text(encoding="utf-8") if doc.is_file() else ""

    if line in text:
        return f"Already noted: {note}"

    if not text.strip():
        out = f"# Project Notes\n\n{HEADING}\n{line}\n"
    elif HEADING in text:
        out = text.rstrip() + f"\n{line}\n"
    else:
        out = text.rstrip() + f"\n\n{HEADING}\n{line}\n"

    doc.write_text(out, encoding="utf-8")
    return f"Saved to AGENT.md: {note}"

def run_tool(name: str, raw: str, cwd: Path, st: dict) -> str:
    try:
        args = json.loads(raw or "{}")
    except json.JSONDecodeError:
        args = {}

    if name == "remember_fact":
        note = str(args.get("note", ""))
        cat = str(args.get("category", "fact"))
        res = save_note(cwd=cwd, note=note, cat=cat)
        if cat == "fact" and note.strip():
            add_item(st["issues"], note)
        return res
    return f"Unknown tool '{name}'."

def main() -> None:
    cwd = Path.cwd()
    st = new_state()

    q = input(" >").strip()
    if q.lower() == "exit":
        return

    msgs = [
        {"role": "system", "content": get_sys_prompt(cwd, st)},
        {"role": "user", "content": q},
    ]
    t = 20
    while t > 0:
        msgs[0]["content"] = get_sys_prompt(cwd, st)

        res = client.chat.completions.create(
            model=model,
            messages=msgs,
            tools=TOOLS,
            tool_choice="auto",
        ).choices[0].message

        if res.tool_calls:
            msgs.append(
                {
                    "role": "assistant",
                    "content": res.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in res.tool_calls
                    ],
                }
            )

            for tc in res.tool_calls:
                out = run_tool(tc.function.name, tc.function.arguments, cwd, st)
                msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": out,
                    }
                )
            continue

        print(res.content or "")
        q = input(" >").strip()
        if q.lower() == "exit":
            break

        msgs.append({"role": "user", "content": q})
        t -= 1
if __name__ == "__main__":
    main()