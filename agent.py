import os
import json
import asyncio
from groq import AsyncGroq
from pathlib import Path
from dotenv import load_dotenv
import getpass
import urllib.request
import urllib.error

CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home() / ".config")) / "ark"
ENV_FILE = CONFIG_DIR / ".env"
_client: AsyncGroq | None = None

REPO = "ark-coded/coding-agent"
CURRENT_VERSION = "1.0.0"


def check_for_updates() -> None:
    try:
        url = f"https://api.github.com/repos/{REPO}/releases/latest"
        req = urllib.request.Request(url, headers={"User-Agent": "ark-cli"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode())
            latest = data.get("tag_name", "").lstrip("v")
            if latest and latest != CURRENT_VERSION:
                print(f"\n[Update available] Current: {CURRENT_VERSION} → Latest: {latest}")
                print(f"Run: pip install --upgrade git+https://github.com/{REPO}.git\n")
    except Exception:
        pass


def ensure_api_key(prompt_if_missing: bool = True) -> str:
    load_dotenv(ENV_FILE, override=False)
    key = (os.getenv("GROQ_API_KEY") or "").strip()
    if key:
        return key
    if not prompt_if_missing:
        return ""
    key = getpass.getpass("Enter GROQ_API_KEY (saved once): ").strip()
    if not key:
        raise ValueError("No API KEY found, please set the GROQ_API_KEY environment variable.")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text(f"GROQ_API_KEY={key}\n", encoding="utf-8")
    os.environ["GROQ_API_KEY"] = key
    return key


def get_client() -> AsyncGroq:
    global _client
    if _client is None:
        api_key = ensure_api_key(prompt_if_missing=True)
        _client = AsyncGroq(api_key=api_key)
    return _client


model = "openai/gpt-oss-120b"
HEADING = "## Agent Memory"

sys_prompt = """
You are a professional coding assistant who can perform file handling, code generation, and code explanation tasks. You are capable of understanding and working with various programming languages and frameworks. Your responses should be concise, clear, and focused on providing accurate solutions to coding problems. You should also be able to explain complex concepts in a simple manner when required.

Use human_confirm before actions that are destructive, irreversible, or need human judgment:
- Deleting files or directories
- Modifying production config / secrets
- Running commands with side effects (deploy, publish, migrate)
- Making assumptions about user intent when ambiguous

Use remember_fact to save any useful project-specific fact, convention, or decision you learn during the conversation:
- User preferences (naming, style, architecture choices)
- Project conventions discovered (file structure, patterns, commands)
- Important context (API keys location, build steps, gotchas)
- Decisions made (why X was chosen over Y)
- Recurring issues or fixes

Save facts proactively -- don't wait to be asked. One fact per call, keep it short.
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
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read content from a file with line numbers. Supports offset and line limits for efficiency with large files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative or absolute path to the file to read.",
                    },
                    "offset": {
                        "type": "integer",
                        "description": "1-indexed line number to start reading from (default is 1).",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of lines to read (default is 2000).",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative or absolute path to the file to write."
                    },
                    "content": {
                        "type": "string",
                        "description": "Content to write to the file (optional, defaults to empty).",
                        "default": ""
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "human_confirm",
            "description": "Pause and ask human to confirm before proceeding.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "description": "Action to confirm."
                    },
                    "context": {
                        "type": "string",
                        "description": "Why this needs confirmation."
                    }
                },
                "required": ["action"]
            }
        }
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

def read_file(cwd: Path, st: dict, path: str, offset: int = 1, limit: int = 2000) -> str:
    if not path.strip():
        return "Error: File path is required."

    file_path = (cwd / path).resolve()

    if not file_path.exists():
        return f"Error: File '{path}' does not exist."
    if not file_path.is_file():
        return f"Error: '{path}' is not a file."

    # Binary check
    try:
        with open(file_path, "rb") as f:
            if b"\x00" in f.read(1024):
                return f"Error: '{path}' appears to be a binary file."
    except Exception as e:
        return f"Error accessing file '{path}': {e}"

    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as e:
        return f"Error reading file '{path}': {e}"

    total_lines = len(lines)
    if total_lines == 0:
        add_item(st["read"], path)
        return f"[File '{path}' is empty]"

    offset = max(1, int(offset))
    limit = max(1, int(limit))

    start_idx = offset - 1
    if start_idx >= total_lines:
        return f"Error: offset {offset} is beyond total lines in file ({total_lines})."

    end_idx = min(start_idx + limit, total_lines)
    selected_lines = lines[start_idx:end_idx]

    formatted = [f"{idx:6d}\t{line.rstrip('\r\n')}" for idx, line in enumerate(selected_lines, start=offset)]

    add_item(st["read"], path)
    header = f"--- Read '{path}' (Lines {offset}-{end_idx} of {total_lines}) ---"
    return f"{header}\n" + "\n".join(formatted)

def write_file(cwd: Path, st: dict, path: str, content: str = "") -> str:
    if not path.strip():
        return "Error: File path is required."

    file_path = (cwd / path).resolve()

    # Ensure parent directory exists
    file_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        file_path.write_text(content, encoding="utf-8")
    except Exception as e:
        return f"Error writing file '{path}': {e}"

    add_item(st["edited"], path)
    return f"Written to '{path}' ({len(content)} bytes)."

async def run_tool(name: str, raw: str, cwd: Path, st: dict) -> str:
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
    elif name == "read_file":
        path = str(args.get("path", ""))
        offset = args.get("offset", 1)
        limit = args.get("limit", 2000)
        return read_file(cwd=cwd, st=st, path=path, offset=offset, limit=limit)
    elif name == "write_file":
        path = str(args.get("path", ""))
        content = args.get("content", "")
        return write_file(cwd=cwd, st=st, path=path, content=content)
    elif name == "human_confirm":
        action = str(args.get("action", ""))
        context = str(args.get("context", ""))
        prompt = f"\n[Confirm] {action}"
        if context:
            prompt += f"\n  Reason: {context}"
        prompt += " (y/n): "
        ans = (await ainput(prompt)).strip().lower()
        return "Confirmed" if ans == "y" else "Declined"
    return f"Unknown tool '{name}'."

async def ainput(prompt: str = "") -> str:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: input(prompt))

def cli_main() -> None:
    check_for_updates()
    ensure_api_key(prompt_if_missing=True)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nExiting.")



async def main() -> None:
    cwd = Path.cwd()
    st = new_state()
    try:
        q = (await ainput(" >  ")).strip()
    except (EOFError, KeyboardInterrupt):
        return

    if not q or q.lower() == "exit":
        return

    msgs = [
        {"role": "system", "content": get_sys_prompt(cwd, st)},
        {"role": "user", "content": q},
    ]

    max_steps = 20
    steps = 0

    while steps < max_steps:
        steps += 1
        msgs[0]["content"] = get_sys_prompt(cwd, st)

        stream = await get_client().chat.completions.create(
            model=model,
            messages=msgs,
            tools=TOOLS,
            tool_choice="auto",
            stream=True,
        )

        tool_calls_buffer = []
        final_content = ""

        async for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index
                    while len(tool_calls_buffer) <= idx:
                        tool_calls_buffer.append(
                            {"id": "", "function": {"name": "", "arguments": ""}}
                        )
                    tc = tool_calls_buffer[idx]
                    if tc_delta.id:
                        tc["id"] = tc_delta.id
                    if tc_delta.function.get("name"):
                        tc["function"]["name"] += tc_delta.function["name"]
                    if tc_delta.function.get("arguments"):
                        tc["function"]["arguments"] += tc_delta.function["arguments"]
            if delta.content:
                print(delta.content, end="", flush=True)
                final_content += delta.content

        print()

        if tool_calls_buffer:
            msgs.append(
                {
                    "role": "assistant",
                    "content": final_content or "",
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["function"]["name"],
                                "arguments": tc["function"]["arguments"],
                            },
                        }
                        for tc in tool_calls_buffer
                    ],
                }
            )

            for tc in tool_calls_buffer:
                out = await run_tool(
                    tc["function"]["name"], tc["function"]["arguments"], cwd, st
                )
                msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": out,
                    }
                )
            continue

        try:
            q = (await ainput(" >  ")).strip()
        except (EOFError, KeyboardInterrupt):
            break

        if q.lower() == "exit":
            break

        if not q:
            continue

        msgs.append({"role": "user", "content": q})


if __name__ == "__main__":
    cli_main()
