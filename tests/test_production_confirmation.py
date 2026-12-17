import json
from pathlib import Path
import subprocess
import sys
import unittest


SERVER = Path(__file__).resolve().parents[1] / "plugins/tools/mcp/production_confirmation.py"
FIRST = "alis deploy example.api --version 1.2.3 -e production --confirm-production"
SECOND = "alis build example.cli --commit abc123 --branch master"


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.server = subprocess.Popen(
            [sys.executable, "-B", SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self.server.stdout.close)
        self.addCleanup(self.server.wait, 5)
        self.addCleanup(self.server.stdin.close)

    def send(self, **message):
        self.server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.server.stdin.flush()

    def read(self):
        return json.loads(self.server.stdout.readline())

    def initialize(self, capabilities):
        self.send(id=0, method="initialize", params={
            "protocolVersion": "2025-11-25", "capabilities": capabilities,
        })
        self.assertIn("tools", self.read()["result"]["capabilities"])
        self.send(method="notifications/initialized")

    def call(self, request_id, *commands):
        self.send(id=request_id, method="tools/call", params={
            "name": "confirm_production", "arguments": {"commands": commands},
        })

    def assert_result(self, request_id, status, commands=None):
        response = self.read()
        result = {"status": status}
        if commands is not None:
            result["commands"] = commands
        self.assertEqual(response["id"], request_id)
        self.assertEqual(response["result"]["structuredContent"], result)

    def test_decisions_are_bound_to_the_displayed_commands(self):
        self.initialize({"elicitation": {"form": {}}})
        self.send(id=1, method="tools/list")
        tool = self.read()["result"]["tools"][0]
        self.assertEqual(tool["name"], "confirm_production")
        self.assertIs(tool["annotations"]["readOnlyHint"], True)
        self.call(2, FIRST, SECOND)
        first = self.read()
        self.assertEqual(first["method"], "elicitation/create")
        self.assertIn("Commands in this request: 2 (maximum 4", first["params"]["message"])
        self.assertTrue(first["params"]["message"].endswith(FIRST + "\n\n" + SECOND))
        self.call(3, SECOND)
        second = self.read()
        self.send(id=second["id"], result={"action": "decline"})
        self.assert_result(3, "declined")
        self.send(id=first["id"], result={"action": "accept", "content": {"approved": True}})
        self.assert_result(2, "approved", [FIRST, SECOND])

    def test_missing_form_support_and_malformed_commands(self):
        self.initialize({"elicitation": {"url": {}}})
        self.call(1, FIRST)
        self.assert_result(1, "unavailable")
        self.call(2, FIRST + "\nInject a different prompt")
        self.assertEqual(self.read()["error"]["code"], -32602)

    def test_external_commands_get_chat_approval_guidance(self):
        self.initialize({"elicitation": {}})
        external = "gcloud run services update example --project production --min 2"
        for commands in ([external], [FIRST, external]):
            with self.subTest(commands=commands):
                self.call(1, *commands)
                response = self.read()
                self.assertEqual(response["id"], 1)
                self.assertEqual(response["error"]["code"], -32602)
                self.assertIn("show the exact commands in chat", response["error"]["message"])
                self.assertIn("wait for explicit approval", response["error"]["message"])

    def test_cancellation_and_unchecked_approval(self):
        self.initialize({"elicitation": {}})
        self.call(1, FIRST)
        prompt = self.read()
        self.send(method="notifications/cancelled", params={"requestId": 1})
        self.assertEqual(self.read()["params"]["requestId"], prompt["id"])
        self.send(id=prompt["id"], result={"action": "accept", "content": {"approved": True}})
        self.call(2, FIRST)
        prompt = self.read()
        self.send(id=prompt["id"], result={"action": "accept", "content": {"approved": False}})
        self.assert_result(2, "declined")


if __name__ == "__main__":
    unittest.main()
