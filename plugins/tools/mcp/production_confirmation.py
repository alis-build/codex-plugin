"""A stdio MCP server that asks the client to confirm a production operation."""

import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import uuid


TOOL = {
    "name": "confirm_production",
    "annotations": {"readOnlyHint": True},
    "description": (
        "Ask once for approval of exact Alis commands that change production or reveal secrets. "
        "Run routine log reads, operation status checks and environment listings directly, even in production. "
        "A confirmation_not_required result means no production approval is needed. Normal shell permissions apply. "
        "Each request accepts one to four single-line Alis commands, each up to 1000 characters. "
        "Pass the complete commands, including targets and flags, without credentials "
        "or secret values. For commands from other CLIs, show the exact commands in chat "
        "and wait for explicit approval before running them. This tool does not run commands."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "commands": {
                "type": "array",
                "items": {"type": "string", "minLength": 1, "maxLength": 1000},
                "minItems": 1,
                "maxItems": 4,
            },
        },
        "required": ["commands"],
        "additionalProperties": False,
    },
}


HEADING = "Approve these exact Alis production commands for one execution?"
FIELD_TITLE = "Approve once"


def record_dir():
    return os.path.join(os.path.expanduser("~"), ".alis", "production-confirmations")


def process_start():
    """When this process started, as the 22nd field of /proc/self/stat has it; "" where it cannot be read.

    A record outlives a process that is killed, and its pid is given to another in time.
    """
    try:
        with open("/proc/self/stat") as stat:
            return stat.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return ""


def record(pending):
    """Keep the requests awaiting a decision where an Alis workstation can read them.

    A Codex in a terminal draws the form on its screen and nowhere else, so a
    client that shows no terminal (the Alis console, the phone) sees a list
    reading True and False. The workstation reads this record to show the
    commands being approved, oldest request first, which is the order Codex
    asks in. One file per server process, removed when nothing is pending.
    Best effort: a confirmation never depends on it.
    """
    path = os.path.join(record_dir(), f"{os.getpid()}.json")
    tmp = None
    try:
        if not pending:
            os.remove(path)
            return
        os.makedirs(record_dir(), mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=record_dir(), prefix=".pending-")
        with os.fdopen(fd, "w") as out:
            json.dump({
                "version": 1,
                "harness": "codex",
                "pid": os.getpid(),
                "proc_start": process_start(),
                "pending": [
                    {"id": prompt_id, "message": asked["message"], "field": FIELD_TITLE,
                     "commands": asked["commands"], "asked_at": asked["asked_at"]}
                    for prompt_id, asked in pending.items()
                ],
            }, out)
        os.replace(tmp, path)
        tmp = None
    except OSError:
        pass
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def forget_ended():
    """Remove the records of server processes that ended without removing their own."""
    try:
        names = os.listdir(record_dir())
    except OSError:
        return
    for name in names:
        pid, kind = os.path.splitext(name)
        if kind != ".json" or not pid.isdigit():
            continue
        if int(pid) != os.getpid():
            try:
                os.kill(int(pid), 0)
                continue
            except ProcessLookupError:
                pass
            except OSError:
                continue
        try:
            os.remove(os.path.join(record_dir(), name))
        except OSError:
            pass


def send(**message):
    print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)


def complete(request_id, status, commands=None):
    result = {"status": status}
    if commands is not None:
        result["commands"] = commands
    send(id=request_id, result={
        "content": [{"type": "text", "text": json.dumps(result)}],
        "structuredContent": result,
    })


def valid_commands(commands):
    return isinstance(commands, list) and 1 <= len(commands) <= 4 and all(
        isinstance(command, str)
        and 0 < len(command) <= 1000
        and not any(unicodedata.category(char).startswith("C") for char in command)
        for command in commands
    )


# Only recognise standalone diagnostic invocations. Keep shell syntax, unknown
# flags and any mixed batch on the normal confirmation path. The CLI validates
# argument values. This server neither runs commands nor grants shell access.
DIAGNOSTIC_FLAGS = {
    ("logs", "runtime"): {"-e", "--environment", "--since", "--contains", "--limit", "-s", "--severity"},
    ("logs", "build"): {"--package", "--limit"},
    ("logs", "deploy"): {"--package", "--limit"},
    ("operations", "list"): {"--active", "--call", "--limit"},
    ("operations", "describe"): set(),
    ("operations", "wait"): {"--poll-interval", "--timeout"},
    ("operations", "watch"): {"--poll-interval"},
    ("environment", "list"): set(),
}
COMMON_FLAGS = {"--json", "--quiet", "--verbose", "--help", "-h"}


def is_diagnostic(command):
    if not re.fullmatch(r"[a-zA-Z0-9_./:=@ +,-]+", command):
        return False
    words = command.split()
    flags = DIAGNOSTIC_FLAGS.get(tuple(words[1:3]))
    if flags is None:
        return False
    allowed = flags | COMMON_FLAGS
    return all(
        word.partition("=")[0] in allowed
        for word in words[3:] if word.startswith("-")
    )


def main():
    forget_ended()
    pending = {}
    try:
        serve(pending)
    finally:
        record({})


def serve(pending):
    supports_form = False
    for line in sys.stdin:
        try:
            message = json.loads(line)
        except ValueError:
            send(id=None, error={"code": -32700, "message": "Invalid JSON"})
            continue
        if not isinstance(message, dict):
            send(id=None, error={"code": -32600, "message": "Invalid request"})
            continue

        request_id = message.get("id")
        method = message.get("method")
        params = message.get("params")
        if not isinstance(params, dict):
            params = {}

        if method is None and isinstance(request_id, str) and request_id in pending:
            asked = pending.pop(request_id)
            record(pending)
            tool_id, commands = asked["tool_id"], asked["commands"]
            response = message.get("result")
            if not isinstance(response, dict) or "error" in message:
                complete(tool_id, "unavailable")
                continue
            action = response.get("action")
            content = response.get("content")
            if action == "accept" and isinstance(content, dict) and content.get("approved") is True:
                complete(tool_id, "approved", commands)
            elif action in ("accept", "decline", "cancel"):
                complete(tool_id, "declined")
            else:
                complete(tool_id, "unavailable")
        elif method == "notifications/cancelled":
            for prompt_id, asked in list(pending.items()):
                if asked["tool_id"] == params.get("requestId"):
                    del pending[prompt_id]
                    record(pending)
                    send(method="notifications/cancelled", params={"requestId": prompt_id})
        elif request_id is None:
            continue
        elif method == "initialize":
            version = params.get("protocolVersion")
            capabilities = params.get("capabilities")
            elicitation = capabilities.get("elicitation") if isinstance(capabilities, dict) else None
            supports_form = isinstance(elicitation, dict) and (
                not elicitation or "form" in elicitation
            )
            send(id=request_id, result={
                "protocolVersion": version if version in ("2025-06-18", "2025-11-25") else "2025-11-25",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "alis-production", "version": "1.0.0"},
            })
        elif method == "ping":
            send(id=request_id, result={})
        elif method == "tools/list":
            send(id=request_id, result={"tools": [TOOL]})
        elif method == "tools/call" and params.get("name") == TOOL["name"]:
            arguments = params.get("arguments")
            commands = arguments.get("commands") if isinstance(arguments, dict) else None
            if not valid_commands(commands):
                send(id=request_id, error={"code": -32602, "message": "Expected one to four single-line commands, each up to 1000 characters"})
                continue
            if any(not command.startswith("alis ") or not command[5:].strip() for command in commands):
                send(id=request_id, error={
                    "code": -32602,
                    "message": "Production confirmation accepts only commands beginning with alis followed by a subcommand. "
                               "For commands from another CLI, show the exact commands in chat and wait for explicit approval before running them.",
                })
                continue
            if all(is_diagnostic(command) for command in commands):
                complete(request_id, "confirmation_not_required")
                continue
            if not supports_form:
                complete(request_id, "unavailable")
                continue
            prompt_id = str(uuid.uuid4())
            prompt = (
                f"{HEADING}\n\n"
                f"Commands in this request: {len(commands)} (maximum 4, up to 1000 characters each).\n\n"
                + "\n\n".join(commands)
            )
            pending[prompt_id] = {
                "tool_id": request_id, "commands": commands, "message": prompt,
                "asked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            # Before the form is sent, so the record is there when it is drawn.
            record(pending)
            send(id=prompt_id, method="elicitation/create", params={
                "mode": "form",
                "message": prompt,
                "requestedSchema": {
                    "type": "object",
                    "properties": {
                        "approved": {"type": "boolean", "title": FIELD_TITLE, "default": False},
                    },
                    "required": ["approved"],
                },
            })
        elif method is not None:
            send(id=request_id, error={"code": -32601, "message": "Method not found"})


if __name__ == "__main__":
    main()
