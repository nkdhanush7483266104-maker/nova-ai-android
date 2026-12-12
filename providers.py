"""Multi-provider AI engine supporting Gemini, OpenAI-compatible, Anthropic, Ollama, and Built-in."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Callable

from storage import PERSONAS, Storage
from tools import execute_tool, get_active_tools

EventCallback = Callable[[dict[str, Any]], None]

PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "builtin": {
        "name": "Built-in Assistant (No API Key)",
        "default_model": "personal-assistant-local",
        "models": ["personal-assistant-local"],
        "requires_key": False,
    },
    "gemini": {
        "name": "Google Gemini",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "requires_key": True,
    },
    "openai": {
        "name": "OpenAI / Compatible (Groq, OpenRouter, DeepSeek)",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "o3-mini", "deepseek-chat", "llama-3.3-70b-versatile"],
        "requires_key": True,
    },
    "anthropic": {
        "name": "Anthropic Claude",
        "default_model": "claude-sonnet-4-20250514",
        "models": ["claude-sonnet-4-20250514", "claude-3-5-haiku-latest"],
        "requires_key": True,
    },
    "ollama": {
        "name": "Ollama (Local Models)",
        "default_model": "llama3.2",
        "models": ["llama3.2", "qwen2.5:7b", "deepseek-r1:8b", "gemma3"],
        "requires_key": False,
    },
}


class ProviderError(Exception):
    """Raised when an upstream AI provider returns a clear configuration or API error."""


def build_system_prompt(persona: str, settings: dict[str, Any]) -> str:
    """Build the effective system prompt for the conversation."""
    persona_info = PERSONAS.get(persona, PERSONAS["assistant"])
    parts = [persona_info["system_prompt"]]

    assistant_name = (settings.get("assistant_name") or "Nova").strip()
    user_name = (settings.get("user_name") or "").strip()
    parts.append(f"Your name is {assistant_name}.")
    if user_name:
        parts.append(f"You are speaking exclusively with {user_name}.")
    parts.append(f"Today's date is {datetime.now().strftime('%A, %B %d, %Y')}.")

    custom = (settings.get("custom_system_prompt") or "").strip()
    if custom:
        parts.append(f"Additional user instructions:\n{custom}")

    return "\n\n".join(parts)


def format_message_with_attachments(content: str, attachments: list[dict[str, Any]] | None) -> str:
    """Append attached text/code files into the prompt context."""
    if not attachments:
        return content
    sections = [content] if content.strip() else []
    for att in attachments:
        name = str(att.get("name", "attachment.txt"))
        body = str(att.get("content", ""))[:20000]
        sections.append(f"\n--- Attached File: {name} ---\n{body}\n--- End of {name} ---")
    return "\n".join(sections)


def run_chat_turn(
    storage: Storage,
    conversation: dict[str, Any],
    settings: dict[str, Any],
    emit: EventCallback,
) -> tuple[str, list[dict[str, Any]]]:
    """Run one assistant response turn (with tool loop) and return (final_text, tool_events)."""
    provider = settings.get("provider", "builtin")
    model = (settings.get("model") or "").strip()
    if not model:
        model = PROVIDER_CATALOG.get(provider, PROVIDER_CATALOG["builtin"])["default_model"]

    system_prompt = build_system_prompt(conversation.get("persona", "assistant"), settings)
    tools = get_active_tools(
        enable_tools=bool(settings.get("enable_tools", True)),
        enable_web_search=bool(settings.get("enable_web_search", True)),
        enable_device_actions=bool(settings.get("enable_device_actions", True)),
    )

    history = _prepare_history(conversation.get("messages", []))
    tool_events: list[dict[str, Any]] = []

    if provider == "builtin":
        reply = _run_builtin(history, conversation.get("persona", "assistant"), settings, storage, tools, tool_events, emit)
        return reply, tool_events
    if provider == "gemini":
        reply = _run_gemini(history, system_prompt, model, settings, storage, tools, tool_events, emit)
        return reply, tool_events
    if provider == "openai":
        reply = _run_openai(history, system_prompt, model, settings, storage, tools, tool_events, emit)
        return reply, tool_events
    if provider == "anthropic":
        reply = _run_anthropic(history, system_prompt, model, settings, storage, tools, tool_events, emit)
        return reply, tool_events
    if provider == "ollama":
        reply = _run_ollama(history, system_prompt, model, settings, storage, tools, tool_events, emit)
        return reply, tool_events

    raise ProviderError(f"Unsupported provider: {provider}")


def _prepare_history(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    prepared: list[dict[str, str]] = []
    for msg in messages[-30:]:
        role = msg.get("role", "user")
        if role not in ("user", "assistant"):
            continue
        text = format_message_with_attachments(
            str(msg.get("content", "")), msg.get("attachments") or []
        )
        prepared.append({"role": role, "content": text})
    return prepared


def _invoke_tool(
    name: str,
    args: dict[str, Any] | str,
    storage: Storage,
    settings: dict[str, Any],
    tool_events: list[dict[str, Any]],
    emit: EventCallback,
) -> dict[str, Any]:
    if isinstance(args, str):
        try:
            parsed_args = json.loads(args) if args.strip() else {}
        except json.JSONDecodeError:
            parsed_args = {"raw": args}
    else:
        parsed_args = args or {}

    emit({"type": "tool_start", "name": name, "arguments": parsed_args})
    result = execute_tool(
        name=name,
        arguments=parsed_args,
        storage=storage,
        enable_web_search=bool(settings.get("enable_web_search", True)),
        enable_device_actions=bool(settings.get("enable_device_actions", True)),
    )
    event = {"name": name, "arguments": parsed_args, "result": result}
    tool_events.append(event)
    emit({"type": "tool_result", **event})
    return result


def _emit_chunked_text(text: str, emit: EventCallback, chunk_size: int = 28) -> None:
    for idx in range(0, len(text), chunk_size):
        emit({"type": "delta", "text": text[idx : idx + chunk_size]})


# --- HTTP Helper ---

def _post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: float = 90.0,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json", "User-Agent": "PersonalAIAssistant/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise ProviderError(f"HTTP {exc.code} from {url}: {err_body[:500]}") from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"Connection failed ({url}): {exc.reason}") from exc


# --- 1. Google Gemini ---

def _run_gemini(
    history: list[dict[str, str]],
    system_prompt: str,
    model: str,
    settings: dict[str, Any],
    storage: Storage,
    tools: list[dict[str, Any]],
    tool_events: list[dict[str, Any]],
    emit: EventCallback,
) -> str:
    api_key = (settings.get("gemini_api_key") or "").strip()
    if not api_key:
        raise ProviderError("Gemini API key is not set. Add it in Settings or switch to Built-in mode.")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
    )

    contents: list[dict[str, Any]] = []
    for msg in history:
        role = "model" if msg["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})

    gemini_tools = (
        [{"functionDeclarations": [{"name": t["name"], "description": t["description"], "parameters": t["parameters"]} for t in tools]}]
        if tools
        else []
    )

    for _ in range(6):
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": float(settings.get("temperature", 0.7))},
        }
        if gemini_tools:
            payload["tools"] = gemini_tools

        data = _post_json(url, payload)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError(f"Gemini returned no candidates: {json.dumps(data)[:300]}")
        parts = candidates[0].get("content", {}).get("parts", [])

        function_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        text_parts = [p.get("text", "") for p in parts if "text" in p]

        if not function_calls:
            final_text = "".join(text_parts).strip() or "I received an empty response."
            _emit_chunked_text(final_text, emit)
            return final_text

        contents.append({"role": "model", "parts": parts})
        response_parts = []
        for fc in function_calls:
            name = fc.get("name", "")
            args = fc.get("args", {})
            result = _invoke_tool(name, args, storage, settings, tool_events, emit)
            response_parts.append(
                {"functionResponse": {"name": name, "response": {"result": result}}}
            )
        contents.append({"role": "user", "parts": response_parts})

    final_text = "I completed several tool steps—let me know if you'd like me to continue."
    _emit_chunked_text(final_text, emit)
    return final_text


# --- 2. OpenAI & Compatible ---

def _run_openai(
    history: list[dict[str, str]],
    system_prompt: str,
    model: str,
    settings: dict[str, Any],
    storage: Storage,
    tools: list[dict[str, Any]],
    tool_events: list[dict[str, Any]],
    emit: EventCallback,
) -> str:
    api_key = (settings.get("openai_api_key") or "").strip()
    base_url = (settings.get("openai_base_url") or "https://api.openai.com/v1").rstrip("/")
    if not api_key and "localhost" not in base_url and "127.0.0.1" not in base_url:
        raise ProviderError("OpenAI-compatible API key is not set. Add it in Settings or switch provider.")

    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}, *history]
    openai_tools = [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
        for t in tools
    ]

    for _ in range(6):
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": float(settings.get("temperature", 0.7)),
        }
        if openai_tools:
            payload["tools"] = openai_tools

        data = _post_json(url, payload, headers=headers)
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError(f"OpenAI endpoint returned no choices: {json.dumps(data)[:300]}")
        message = choices[0].get("message", {})
        tool_calls = message.get("tool_calls") or []

        if not tool_calls:
            final_text = (message.get("content") or "").strip() or "I received an empty response."
            _emit_chunked_text(final_text, emit)
            return final_text

        messages.append(
            {
                "role": "assistant",
                "content": message.get("content") or "",
                "tool_calls": tool_calls,
            }
        )
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            args = fn.get("arguments", "{}")
            result = _invoke_tool(name, args, storage, settings, tool_events, emit)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", name),
                    "content": json.dumps(result),
                }
            )

    final_text = "I completed several tool steps—let me know if you'd like me to continue."
    _emit_chunked_text(final_text, emit)
    return final_text


# --- 3. Anthropic Claude ---

def _run_anthropic(
    history: list[dict[str, str]],
    system_prompt: str,
    model: str,
    settings: dict[str, Any],
    storage: Storage,
    tools: list[dict[str, Any]],
    tool_events: list[dict[str, Any]],
    emit: EventCallback,
) -> str:
    api_key = (settings.get("anthropic_api_key") or "").strip()
    if not api_key:
        raise ProviderError("Anthropic API key is not set. Add it in Settings or switch provider.")

    url = "https://api.anthropic.com/v1/messages"
    headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    messages: list[dict[str, Any]] = [
        {"role": m["role"], "content": m["content"]} for m in history
    ]
    claude_tools = [
        {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
        for t in tools
    ]

    for _ in range(6):
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": 2048,
            "system": system_prompt,
            "messages": messages,
            "temperature": min(1.0, float(settings.get("temperature", 0.7))),
        }
        if claude_tools:
            payload["tools"] = claude_tools

        data = _post_json(url, payload, headers=headers)
        content_blocks = data.get("content") or []
        tool_uses = [b for b in content_blocks if b.get("type") == "tool_use"]
        text_blocks = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]

        if not tool_uses:
            final_text = "".join(text_blocks).strip() or "I received an empty response."
            _emit_chunked_text(final_text, emit)
            return final_text

        messages.append({"role": "assistant", "content": content_blocks})
        tool_results = []
        for tu in tool_uses:
            name = tu.get("name", "")
            args = tu.get("input", {})
            result = _invoke_tool(name, args, storage, settings, tool_events, emit)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tu.get("id", ""),
                    "content": json.dumps(result),
                }
            )
        messages.append({"role": "user", "content": tool_results})

    final_text = "I completed several tool steps—let me know if you'd like me to continue."
    _emit_chunked_text(final_text, emit)
    return final_text


# --- 4. Ollama Local ---

def _run_ollama(
    history: list[dict[str, str]],
    system_prompt: str,
    model: str,
    settings: dict[str, Any],
    storage: Storage,
    tools: list[dict[str, Any]],
    tool_events: list[dict[str, Any]],
    emit: EventCallback,
) -> str:
    base_url = (settings.get("ollama_base_url") or "http://localhost:11434").rstrip("/")
    url = f"{base_url}/api/chat"
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}, *history]
    ollama_tools = [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
        for t in tools
    ]

    use_tools = bool(ollama_tools)
    for _ in range(6):
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": float(settings.get("temperature", 0.7))},
        }
        if use_tools:
            payload["tools"] = ollama_tools

        try:
            data = _post_json(url, payload, timeout=120.0)
        except ProviderError as exc:
            if use_tools and "does not support tools" in str(exc).lower():
                use_tools = False
                continue
            raise

        message = data.get("message", {})
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            final_text = (message.get("content") or "").strip() or "I received an empty response."
            _emit_chunked_text(final_text, emit)
            return final_text

        messages.append(message)
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            args = fn.get("arguments", {})
            result = _invoke_tool(name, args, storage, settings, tool_events, emit)
            messages.append({"role": "tool", "content": json.dumps(result)})

    final_text = "I completed several tool steps—let me know if you'd like me to continue."
    _emit_chunked_text(final_text, emit)
    return final_text


# --- 5. Built-in Local Smart Assistant (Zero API Key) ---

def _run_builtin(
    history: list[dict[str, str]],
    persona: str,
    settings: dict[str, Any],
    storage: Storage,
    tools: list[dict[str, Any]],
    tool_events: list[dict[str, Any]],
    emit: EventCallback,
) -> str:
    """Offline-capable smart personal assistant with live tool execution."""
    user_text = history[-1]["content"] if history else ""
    lower = user_text.lower().strip()
    tool_names = {t["name"] for t in tools}
    assistant_name = (settings.get("assistant_name") or "Nova").strip()
    user_name = (settings.get("user_name") or "").strip()
    greeting_name = f", {user_name}" if user_name else ""

    reply_parts: list[str] = []

    # 0. Open App or Website intent (e.g. "open instagram", "launch youtube")
    if "open_app_or_site" in tool_names:
        open_match = re.match(
            r"^(?:please\s+)?(?:open|launch|start|visit|go\s+to)\s+(.+?)\s*$",
            user_text.strip(),
            re.IGNORECASE,
        )
        if open_match:
            target = open_match.group(1).strip().rstrip(".!?")
            if target and not re.match(r"^(?:settings|sidebar|file\s+)", target, re.I):
                res = _invoke_tool(
                    "open_app_or_site",
                    {"target": target},
                    storage,
                    settings,
                    tool_events,
                    emit,
                )
                if res.get("ok"):
                    reply_parts.append(
                        f"Opening **{res['label']}** ([{res['url']}]({res['url']}))."
                    )
                else:
                    reply_parts.append(f"Could not open `{target}`: {res.get('error')}")

    # 0b. Timed Reminder intent (e.g. "remind me in 5 minutes to drink water")
    if "manage_reminders" in tool_names and not reply_parts:
        rem_match = re.match(
            r"^(?:remind\s+me|set\s+(?:a\s+)?(?:reminder|timer|alarm))\s+(?:in|for)\s+(\d+(?:\.\d+)?)\s*(?:min(?:ute)?s?|m)\s*(?:to|for|:)?\s*(.+)$",
            user_text.strip(),
            re.IGNORECASE,
        )
        if rem_match:
            mins = float(rem_match.group(1))
            title = rem_match.group(2).strip()
            res = _invoke_tool(
                "manage_reminders",
                {"action": "add", "title": title, "minutes": mins},
                storage,
                settings,
                tool_events,
                emit,
            )
            if res.get("ok"):
                reply_parts.append(
                    f"Reminder set for **{mins:g} minute(s)**: **{res['reminder']['title']}**."
                )

    # 0c. Workspace File Manager intent
    if "manage_files" in tool_names and not reply_parts:
        if re.search(r"\b(list|show)\s+(my\s+)?files\b", lower):
            res = _invoke_tool("manage_files", {"action": "list"}, storage, settings, tool_events, emit)
            files = res.get("files", [])
            if not files:
                reply_parts.append("Your assistant workspace folder is empty.")
            else:
                lines = ["Files in your workspace:"]
                for f in files:
                    lines.append(f"- `{f['name']}` ({f['size']} bytes)")
                reply_parts.append("\n".join(lines))
        else:
            write_match = re.match(
                r"^(?:create|write|save)\s+file\s+([^\s:]+)\s*[:\-]\s*(.+)$",
                user_text.strip(),
                re.IGNORECASE | re.DOTALL,
            )
            read_match = re.match(r"^(?:read|open)\s+file\s+([^\s]+)$", user_text.strip(), re.IGNORECASE)
            if write_match:
                res = _invoke_tool(
                    "manage_files",
                    {
                        "action": "write",
                        "filename": write_match.group(1),
                        "content": write_match.group(2),
                    },
                    storage,
                    settings,
                    tool_events,
                    emit,
                )
                if res.get("ok"):
                    reply_parts.append(f"Saved file `{res['filename']}` ({res['bytes']} bytes).")
                else:
                    reply_parts.append(f"Could not write file: {res.get('error')}")
            elif read_match:
                res = _invoke_tool(
                    "manage_files",
                    {"action": "read", "filename": read_match.group(1)},
                    storage,
                    settings,
                    tool_events,
                    emit,
                )
                if res.get("ok"):
                    reply_parts.append(f"**{res['filename']}**:\n```\n{res['content']}\n```")
                else:
                    reply_parts.append(f"Could not read file: {res.get('error')}")

    # 1. Date/time intent
    if "get_current_datetime" in tool_names and re.search(
        r"\b(what time|current time|today'?s date|what date|what day is it)\b", lower
    ):
        res = _invoke_tool("get_current_datetime", {}, storage, settings, tool_events, emit)
        if res.get("ok"):
            reply_parts.append(f"It is currently **{res['local_readable']}**.")

    # 2. Task management intents
    if "manage_tasks" in tool_names:
        add_match = re.match(
            r"^(?:add|create|remind me to|new)\s+(?:a\s+)?(?:task|todo|to-do)[:\s]+(.+)$",
            user_text.strip(),
            re.IGNORECASE,
        )
        if add_match:
            task_title = add_match.group(1).strip()
            res = _invoke_tool(
                "manage_tasks",
                {"action": "add", "title": task_title},
                storage,
                settings,
                tool_events,
                emit,
            )
            if res.get("ok"):
                t = res["task"]
                reply_parts.append(f"Added task **`{t['id']}`**: **{t['title']}**.")
        elif re.search(r"\b(list|show|my|check)\s+(all\s+)?(tasks|todos|to-do|to do)\b", lower):
            res = _invoke_tool("manage_tasks", {"action": "list"}, storage, settings, tool_events, emit)
            tasks = res.get("tasks", [])
            if not tasks:
                reply_parts.append("Your task list is currently empty! Say `add task: Finish physics homework` to add one.")
            else:
                lines = ["Here are your tasks:"]
                for t in tasks:
                    mark = "[x]" if t["status"] == "done" else "[ ]"
                    lines.append(f"- {mark} **{t['title']}** (`{t['id']}`, {t['priority']})")
                reply_parts.append("\n".join(lines))
        elif re.match(r"^(?:complete|finish|done)\s+task[:\s]+([a-z0-9]+)$", lower):
            tid = re.match(r"^(?:complete|finish|done)\s+task[:\s]+([a-z0-9]+)$", lower).group(1)
            res = _invoke_tool(
                "manage_tasks",
                {"action": "complete", "task_id": tid},
                storage,
                settings,
                tool_events,
                emit,
            )
            if res.get("ok"):
                reply_parts.append(f"Marked task **{res['task']['title']}** as done!")
            else:
                reply_parts.append(f"Could not update task: {res.get('error')}")

    # 3. Note saving / searching intents
    if "save_note" in tool_names:
        note_match = re.match(
            r"^save\s+note\s+(?:titled\s+)?[\"']?([^:\"'\n]+)[\"']?\s*[:\-]\s*(.+)$",
            user_text.strip(),
            re.IGNORECASE | re.DOTALL,
        )
        if note_match:
            res = _invoke_tool(
                "save_note",
                {"title": note_match.group(1).strip(), "content": note_match.group(2).strip()},
                storage,
                settings,
                tool_events,
                emit,
            )
            if res.get("ok"):
                reply_parts.append(f"Saved note **{res['note']['title']}** (`{res['note']['id']}`).")

    if "search_notes" in tool_names and re.search(r"\b(search|find|show|list)\s+(my\s+)?notes?\b", lower):
        q_match = re.search(r"notes?\s+(?:about|for|matching)\s+(.+)$", user_text.strip(), re.IGNORECASE)
        query = q_match.group(1).strip() if q_match else ""
        res = _invoke_tool("search_notes", {"query": query}, storage, settings, tool_events, emit)
        notes = res.get("notes", [])
        if not notes:
            reply_parts.append("No saved notes matched your query.")
        else:
            lines = ["Here are your matching notes:"]
            for n in notes:
                lines.append(f"- **{n['title']}**: {n['content'][:160]}")
            reply_parts.append("\n".join(lines))

    # 4. Math calculation intent
    if "calculate" in tool_names and not reply_parts:
        expr_candidate = _extract_math_expression(user_text)
        if expr_candidate:
            res = _invoke_tool(
                "calculate", {"expression": expr_candidate}, storage, settings, tool_events, emit
            )
            if res.get("ok"):
                reply_parts.append(
                    f"**Calculation:** `{res['expression']}` = **{res['result']}**"
                )

    # 5. Web search intent
    if "web_search" in tool_names and not reply_parts:
        search_query = _extract_search_query(user_text)
        if search_query:
            res = _invoke_tool(
                "web_search", {"query": search_query, "max_results": 4}, storage, settings, tool_events, emit
            )
            if res.get("ok") and res.get("results"):
                lines = [f"Here is what I found on the web for **{search_query}**:\n"]
                for item in res["results"]:
                    lines.append(f"- **[{item['title']}]({item['url']})** ({item['source']})\n  {item['snippet']}")
                reply_parts.append("\n".join(lines))
            elif not res.get("ok"):
                reply_parts.append(
                    f"I tried searching the web for **{search_query}**, but hit a network issue:\n> {res.get('error')}"
                )

    # 6. General conversational / study / work response if no specific tool matched
    if not reply_parts:
        if any(greet in lower for greet in ("hello", "hi", "hey", "good morning", "good evening")) and len(lower) < 40:
            reply_parts.append(
                f"Hello{greeting_name}! I'm **{assistant_name}**, your personal AI assistant.\n\n"
                "Here is what I can do for you right now (even without an API key):\n"
                "- **Open apps & websites**: e.g. `open instagram`, `open youtube`, `open gmail`\n"
                "- **Set reminders**: e.g. `remind me in 10 minutes to stretch`\n"
                "- **Solve math**: e.g. `calculate (25 * 4) + sqrt(144)`\n"
                "- **Search the web**: e.g. `search web for photosynthesis`\n"
                "- **Manage tasks, notes & files**: e.g. `add task: Study Chapter 4`, `list my files`\n\n"
                "To unlock full generative reasoning for essays, coding, and deep study Q&A across **Google Gemini, OpenAI, Groq, DeepSeek, Anthropic Claude, or Local Ollama**, click **Settings** in the sidebar!"
            )
        else:
            persona_tip = {
                "study": "You're in **Study Tutor** mode.",
                "work": "You're in **Work & Coding** mode.",
                "creative": "You're in **Writer & Brainstorm** mode.",
            }.get(persona, "You're in **Personal Assistant** mode.")
            reply_parts.append(
                f"I'm currently running in **Built-in Local Mode** (no external LLM API key configured yet). {persona_tip}\n\n"
                f"Your message: *\"{user_text[:200]}\"*\n\n"
                "I can immediately run tools for you:\n"
                "- Try `search web for <topic>` to look up answers online\n"
                "- Try `calculate <expression>` for instant math\n"
                "- Try `add task: <title>` or `save note <title>: <content>` to organize your work\n\n"
                "Or open **Settings** (gear icon) and connect **Gemini**, **OpenAI / Groq / DeepSeek**, **Claude**, or **Ollama** to have full AI conversations on any topic!"
            )

    final_text = "\n\n".join(reply_parts)
    _emit_chunked_text(final_text, emit)
    return final_text


def _extract_math_expression(text: str) -> str | None:
    stripped = text.strip()
    calc_prefix = re.match(r"^(?:calc(?:ulate)?|compute|eval(?:uate)?|what is)\s+(.+?)[\?\.!]*$", stripped, re.I)
    if calc_prefix:
        cand = calc_prefix.group(1).strip()
        if re.fullmatch(r"[0-9\s\+\-\*\/\%\(\)\.\,\^a-zA-Z_]+", cand) and any(ch.isdigit() for ch in cand):
            return cand
    if re.fullmatch(r"[0-9\s\+\-\*\/\%\(\)\.\^]+", stripped) and any(op in stripped for op in "+-*/^"):
        return stripped
    return None


def _extract_search_query(text: str) -> str | None:
    stripped = text.strip()
    patterns = [
        r"^(?:search(?:\s+the)?\s+web\s+for|web\s+search(?:\s+for)?|google|look\s+up|find\s+online)\s+(.+)$",
        r"^(?:who\s+is|what\s+is|explain|tell\s+me\s+about)\s+(.+?)[\?]*$",
    ]
    for pat in patterns:
        m = re.match(pat, stripped, re.IGNORECASE)
        if m:
            q = m.group(1).strip().rstrip("?!.")
            if q:
                return q
    return None
