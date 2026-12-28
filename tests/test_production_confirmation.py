import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SERVER = Path(__file__).resolve().parents[1] / "plugins/tools/mcp/production_confirmation.py"
FIRST = "alis deploy example.api --version 1.2.3 -e production --confirm-production"
SECOND = "alis build example.cli --commit abc123 --branch master"


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        # The server keeps what it is asking under the home directory.
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.records = Path(home.name) / ".alis/production-confirmations"
        self.server = subprocess.Popen(
            [sys.executable, "-B", SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, env={**os.environ, "HOME": home.name},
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

    def recorded(self):
        """The requests the server's record holds, oldest first; none when there is no record."""
        path = self.records / f"{self.server.pid}.json"
        if not path.exists():
            return []
        record = json.loads(path.read_text())
        self.assertEqual((record["version"], record["harness"], record["pid"]), (1, "codex", self.server.pid))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return record["pending"]

    def assert_result(self, request_id, status, commands=None):
        response = self.read()
        result = {"status": status}
        if commands is not None:
            result["commands"] = commands
        self.assertEqual(response["id"], request_id)
        self.assertEqual(response["result"]["structuredContent"], result)

    def test_post_deploy_logs_need_no_form_or_pending_record(self):
        self.initialize({"elicitation": {"form": {}}})
        self.call(1,
                  "alis logs runtime example.app.v2 -e prod --since 5m --contains /auth/start --limit 10 --json",
                  "alis logs deploy operations/abc-123 --limit 1100 --json")
        self.assert_result(1, "confirmation_not_required")
        self.assertFalse(self.records.exists())

    def test_diagnostics_do_not_fall_back_to_chat_without_forms(self):
        self.initialize({})
        self.call(1, "alis logs build operations/123 --limit=100",
                  "alis operations list --active", "alis operations describe operations/123",
                  "alis environment list example.app --json")
        self.assert_result(1, "confirmation_not_required")
        self.call(2, "alis operations wait operations/123 --timeout 1h",
                  "alis operations watch operations/123 --poll-interval=2s")
        self.assert_result(2, "confirmation_not_required")

    def test_mixed_and_unrecognised_requests_still_require_a_decision(self):
        self.initialize({"elicitation": {"form": {}}})
        read = "alis logs deploy operations/123"
        for commands in [
            [read, FIRST], ["alis operations cancel operations/123"],
            ["alis environment variables example.app -e prod --reveal"],
            [read + " --confirm-production"], [read + " --unknown"],
            [read + " && " + FIRST], [read + "; " + FIRST],
            [read + " > file"], [read + " $(" + FIRST + ")"],
            ["alis logs deploy-extra operations/123"],
        ]:
            with self.subTest(commands=commands):
                self.call(1, *commands)
                prompt = self.read()
                self.assertEqual(prompt["method"], "elicitation/create")
                self.assertEqual(self.recorded()[0]["commands"], commands)
                self.send(id=prompt["id"], result={"action": "decline"})
                self.assert_result(1, "declined")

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

    def test_pending_requests_are_recorded_for_the_workstation(self):
        self.initialize({"elicitation": {"form": {}}})
        self.assertEqual(self.recorded(), [])
        self.call(1, FIRST, SECOND)
        first = self.read()
        # What is recorded is what the form shows, there by the time it is drawn.
        (asked,) = self.recorded()
        self.assertEqual(asked["id"], first["id"])
        self.assertEqual(asked["message"], first["params"]["message"])
        self.assertEqual(asked["field"], first["params"]["requestedSchema"]["properties"]["approved"]["title"])
        self.assertEqual(asked["commands"], [FIRST, SECOND])
        self.assertRegex(asked["asked_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        # Oldest first: the order the client asks in.
        self.call(2, SECOND)
        second = self.read()
        self.assertEqual([one["id"] for one in self.recorded()], [first["id"], second["id"]])
        # A request leaves the record before its decision is returned.
        self.send(id=first["id"], result={"action": "accept", "content": {"approved": False}})
        self.assert_result(1, "declined")
        self.assertEqual([one["id"] for one in self.recorded()], [second["id"]])
        self.send(method="notifications/cancelled", params={"requestId": 2})
        self.assertEqual(self.read()["params"]["requestId"], second["id"])
        self.assertFalse((self.records / f"{self.server.pid}.json").exists())

    def test_a_record_does_not_outlive_its_server(self):
        self.initialize({"elicitation": {"form": {}}})
        self.call(1, FIRST)
        self.read()
        self.assertEqual(len(self.recorded()), 1)
        # A server that was killed leaves its record; the next one to start removes it.
        ended = subprocess.Popen([sys.executable, "-c", "pass"])
        ended.wait()
        left = self.records / f"{ended.pid}.json"
        left.write_text("{}")
        self.server.stdin.close()
        self.server.wait(5)
        self.assertEqual(list(self.records.glob("*.json")), [left])
        subprocess.run(
            [sys.executable, "-B", SERVER], input="", text=True, check=True,
            env={**os.environ, "HOME": str(self.records.parents[1])},
        )
        self.assertEqual(list(self.records.iterdir()), [])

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
