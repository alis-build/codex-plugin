"""A stdio MCP server that asks the client to confirm a production operation."""

import json
import sys
import unicodedata
import uuid


TOOL = {
    "name": "confirm_production",
    "annotations": {"readOnlyHint": True},
    "description": (
        "Ask the human to approve the exact pinned Alis production commands once. "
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


def main():
    supports_form = False
    pending = {}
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
            tool_id, commands = pending.pop(request_id)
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
            for prompt_id, (tool_id, _) in list(pending.items()):
                if tool_id == params.get("requestId"):
                    del pending[prompt_id]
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
            if not supports_form:
                complete(request_id, "unavailable")
                continue
            prompt_id = str(uuid.uuid4())
            pending[prompt_id] = (request_id, commands)
            send(id=prompt_id, method="elicitation/create", params={
                "mode": "form",
                "message": "Approve these exact Alis production commands for one execution?\n\n"
                           f"Commands in this request: {len(commands)} (maximum 4, up to 1000 characters each).\n\n"
                           + "\n\n".join(commands),
                "requestedSchema": {
                    "type": "object",
                    "properties": {
                        "approved": {"type": "boolean", "title": "Approve once", "default": False},
                    },
                    "required": ["approved"],
                },
            })
        elif method is not None:
            send(id=request_id, error={"code": -32601, "message": "Method not found"})


if __name__ == "__main__":
    main()
