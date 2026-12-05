import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import risk_lens


REPORT = {
    "risk": "medium",
    "summary": "The isolated report introduces questions about refunds.",
    "existing_expectations": ["Existing order views remain unchanged."],
    "uncertainties": ["Refund aggregation is unspecified."],
    "evidence": ["head:report.py:1"],
    "review_questions": ["Should refunded orders count?"],
    "operational_checks": [],
    "limitations": [],
}


def call(name, arguments):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "call_test", "type": "function",
                        "function": {"name": name, "arguments": json.dumps(arguments)}}],
    }


def final_report():
    return {"role": "assistant", "content": json.dumps(REPORT)}


class FakeClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def complete(self, messages, allow_tools):
        self.requests.append((json.loads(json.dumps(messages)), allow_tools))
        return next(self.responses)


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.test")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        (self.root / ".risk-lens").mkdir()
        (self.root / risk_lens.CONTEXT_PATH).write_text("Existing order views are important.")
        (self.root / "orders.py").write_text("def orders():\n    return 'current'\n")
        (self.root / "removed.txt").write_text("Old document")
        (self.root / "long.txt").write_text("\n".join(f"line {i}" for i in range(450)))
        (self.root / "binary.bin").write_bytes(b"\x00\xff")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        (self.root / risk_lens.CONTEXT_PATH).write_text("Head context must not replace base context.")
        (self.root / "report.py").write_text("from orders import orders\n")
        (self.root / "removed.txt").unlink()
        self.git("add", ".")
        self.git("commit", "-qm", "new report")
        (self.root / "untracked-secret.txt").write_text("NOT_COMMITTED")
        (self.root / "orders.py").write_text("uncommitted change")
        self.repo = risk_lens.Repository(self.root, self.base, "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True)

    def test_context_is_from_base(self):
        self.assertEqual(self.repo.context()["text"], "Existing order views are important.")
        self.assertIn("Head context", self.repo.read_file(risk_lens.CONTEXT_PATH)["lines"][0]["text"])

    def test_changes_and_diff(self):
        self.assertEqual(self.repo.list_changes()["items"],
                         [risk_lens.CONTEXT_PATH, "removed.txt", "report.py"])
        self.assertIn("+from orders import orders", self.repo.read_diff("report.py")["text"])
        self.assertIn("-Old document", self.repo.read_diff("removed.txt")["text"])
        with self.assertRaises(risk_lens.ReviewError):
            self.repo.read_diff("orders.py")

    def test_snapshot_reads_and_search(self):
        self.assertEqual(self.repo.read_file("orders.py")["lines"][1]["text"], "    return 'current'")
        matches = self.repo.search_text("orders")["items"]
        self.assertIn("report.py", [hit["path"] for hit in matches])
        self.assertEqual(self.repo.search_text("NOT_COMMITTED")["items"], [])
        self.assertEqual(self.repo.search_text("orders", prefix="report")["total"], 1)
        self.assertEqual(self.repo.search_text("orders", revision="base", prefix="report")["total"], 0)
        self.assertNotIn("untracked-secret.txt", self.repo.list_files()["items"])

    def test_reads_are_bounded_to_tracked_files(self):
        for path in ("../secret.txt", "/etc/passwd", "untracked-secret.txt", "binary.bin", "removed.txt"):
            with self.subTest(path=path), self.assertRaises(risk_lens.ReviewError):
                self.repo.read_file(path)
        self.assertEqual(self.repo.read_file("removed.txt", "base")["lines"][0]["text"], "Old document")
        with self.assertRaises(risk_lens.ReviewError):
            self.repo.read_file("orders.py", "HEAD~1")

    def test_line_pagination(self):
        first = self.repo.read_file("long.txt")
        second = self.repo.read_file("long.txt", start_line=first["next_line"])
        third = self.repo.read_file("long.txt", start_line=second["next_line"])
        self.assertEqual(first["lines"][0]["line"], 1)
        self.assertEqual(third["lines"][-1]["line"], 450)
        self.assertIsNone(third["next_line"])

    def test_agent_chooses_tools_and_result(self):
        client = FakeClient([call("search_text", {"query": "orders"}),
                             call("read_file", {"path": "orders.py", "revision": "base"}),
                             final_report()])
        output = risk_lens.review(self.repo, client, "Add report")
        self.assertEqual(output["risk"], REPORT["risk"])
        self.assertEqual(output["review_scope"]["tool_calls"], 2)
        initial = json.loads(client.requests[0][0][1]["content"])
        self.assertEqual(initial["intent"], "Add report")
        self.assertIn("Existing order views", initial["repository_context"]["text"])
        self.assertEqual(client.requests[2][0][-1]["role"], "tool")
        self.assertIn("return 'current'", client.requests[2][0][-1]["content"])

    def test_budget_reports_limit(self):
        client = FakeClient([call("list_changes", {}), final_report()])
        result = risk_lens.review(self.repo, client, max_rounds=1)
        self.assertFalse(client.requests[1][1])
        self.assertTrue(result["review_scope"]["investigation_budget_reached"])

    def test_invalid_tool_arguments_are_visible_to_model(self):
        client = FakeClient([call("read_file", {"path": "../outside"}), final_report()])
        risk_lens.review(self.repo, client)
        self.assertIn("error", json.loads(client.requests[1][0][-1]["content"]))

    def test_no_context_is_supported(self):
        self.git("rm", "-q", risk_lens.CONTEXT_PATH)
        self.git("commit", "-qm", "remove context")
        repo = risk_lens.Repository(self.root, "HEAD", "HEAD")
        self.assertIsNone(repo.context())

    def test_cli_with_mock_http_provider(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                response = call("read_file", {"path": "report.py"}) if len(received) == 1 else final_report()
                payload = json.dumps({"choices": [{"message": response, "finish_reason":
                    "tool_calls" if "tool_calls" in response else "stop"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            process = subprocess.run(
                [sys.executable, str(Path(risk_lens.__file__).resolve()),
                 "--repo", str(self.root), "--base", self.base, "--model", "mock",
                 "--base-url", f"http://127.0.0.1:{server.server_port}/v1", "--trace"],
                env=dict(os.environ, RISK_LENS_API_KEY="mock-key"),
                capture_output=True, text=True, timeout=15,
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["risk"], "medium")
        self.assertIn("read_file", process.stderr)
        self.assertEqual(received[0]["tool_choice"], "auto")
        self.assertIn("from orders import orders", received[1]["messages"][-1]["content"])


class ReportTests(unittest.TestCase):
    def test_invalid_report_fails_instead_of_guessing(self):
        for content in ("not json", "[]", json.dumps({"risk": "high"}),
                        json.dumps(dict(REPORT, risk="critical")),
                        json.dumps(dict(REPORT, evidence=[12]))):
            with self.subTest(content=content), self.assertRaises(risk_lens.ReviewError):
                risk_lens.parse_report(content)

    def test_all_risk_levels_are_model_decisions(self):
        for label in ("low", "medium", "high"):
            self.assertEqual(risk_lens.parse_report(json.dumps(dict(REPORT, risk=label)))["risk"], label)


if __name__ == "__main__":
    unittest.main()
