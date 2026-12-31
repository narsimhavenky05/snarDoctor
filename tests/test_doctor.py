import contextlib
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from snardoctor.cli import main
from snardoctor.config import Contract, load
from snardoctor.checks import run
from snardoctor.model import Result, Status
from snardoctor.report import render


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def contract(self, text):
        path = self.root / "snardoctor.toml"
        path.write_text(text, encoding="utf-8")
        return load(path)

    def test_valid_contract(self):
        c = self.contract('schema=1\n[requirements]\ntools=["git","git"]\nports=[3000]\n')
        self.assertEqual(c.tools, ("git",))
        self.assertEqual(c.ports, (3000,))

    def test_reject_invalid_inputs(self):
        for value in ('tools=["sh"]', 'ports=[true]', 'ports=[65536]', 'files=["../secret"]', 'env=["PATH;echo"]', 'unknown=1'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.contract("schema=1\n[requirements]\n" + value)

    def test_oversized_contract_rejected(self):
        oversized = 'schema=1\n[requirements]\n#' + ('a' * 65536)
        with self.assertRaisesRegex(ValueError, "64 KiB"):
            self.contract(oversized)

    def test_malformed_toml_rejected(self):
        with self.assertRaises(ValueError):
            self.contract("schema = [broken")

    def test_absolute_file_paths_rejected(self):
        for absolute in ("/etc/passwd", "C:/Windows/win.ini", "C:\\Windows\\win.ini"):
            with self.subTest(path=absolute), self.assertRaises(ValueError):
                self.contract(f"schema=1\n[requirements]\nfiles=['{absolute}']")

    def test_duplicate_values_deduplicated(self):
        c = self.contract(
            'schema=1\n[requirements]\n'
            'tools=["git","python","git"]\n'
            'env=["FOO","BAR","FOO"]\n'
            'files=["README.md","README.md"]\n'
            'ports=[3000,8000,3000]\n'
            'services=[5432,5432]\n'
        )
        self.assertEqual(c.tools, ("git", "python"))
        self.assertEqual(c.env, ("FOO", "BAR"))
        self.assertEqual(c.files, ("README.md",))
        self.assertEqual(c.ports, (3000, 8000))
        self.assertEqual(c.services, (5432,))

    def test_symlink_outside_project_fails(self):
        with tempfile.TemporaryDirectory() as external_dir:
            outside = Path(external_dir).resolve() / "secret.txt"
            outside.write_text("outside-secret", encoding="utf-8")
            link = self.root / "escape.txt"
            try:
                link.symlink_to(outside)
            except OSError:
                with patch.object(Path, "resolve", return_value=outside):
                    result = run(self.root, Contract(files=("escape.txt",)))[-1]
            else:
                result = run(self.root, Contract(files=("escape.txt",)))[-1]
            self.assertEqual(result.status, Status.FAIL)
            self.assertIn("outside project", result.message)
            self.assertNotIn("outside-secret", result.message)

    def test_missing_file(self):
        result = run(self.root, Contract(files=("missing.txt",)))[-1]
        self.assertEqual(result.status, Status.FAIL)

    def test_existing_file(self):
        (self.root / "README.md").touch()
        result = run(self.root, Contract(files=("README.md",)))[-1]
        self.assertEqual(result.status, Status.PASS)

    def test_env_no_value(self):
        with patch.dict(os.environ, {"TEST_SECRET": "private-value"}):
            results = run(self.root, Contract(env=("TEST_SECRET",)))
        for format_ in ("text", "json", "markdown", "html"):
            self.assertNotIn("private-value", render(results, format_))
        self.assertEqual(results[-1].status, Status.PASS)

    def test_missing_tool(self):
        with patch("shutil.which", return_value=None):
            self.assertEqual(run(self.root, Contract(tools=("git",)))[-1].status, Status.FAIL)

    def test_no_network_default(self):
        with patch("socket.socket", side_effect=AssertionError("Unexpected socket")):
            results = run(self.root, Contract(ports=(3000,), services=(5432,)))
        self.assertEqual([r.status for r in results[-2:]], [Status.SKIP, Status.SKIP])

    def test_local_service(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            result = run(self.root, Contract(services=(port,)), True)[-1]
            self.assertEqual(result.status, Status.PASS)

    def test_html_escaped(self):
        report = render(
            [
                Result(
                    'x"><script>alert(1)</script>',
                    "test",
                    Status.FAIL,
                    "<script>alert(1)</script>",
                    '<img src=x onerror="alert(2)">',
                )
            ],
            "html",
        )
        self.assertNotIn("<script>", report)
        self.assertNotIn("<img ", report)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", report)
        self.assertIn("&lt;img src=x onerror=&quot;alert(2)&quot;&gt;", report)

    def test_html_report_accessibility_and_summary(self):
        report = render(
            [
                Result("a", "system", Status.PASS, "ok"),
                Result("w", "extension", Status.WARN, "heads up", "review it"),
                Result("b", "runtime", Status.FAIL, "bad", "fix it"),
                Result("c", "network", Status.SKIP, "skipped"),
            ],
            "html",
        )
        self.assertIn("<main>", report)
        self.assertIn("<caption>Diagnostic check results</caption>", report)
        self.assertIn('<th scope="col">Status</th>', report)
        self.assertIn("Total: 4 | Passed: 1 | Warnings: 1 | Failed: 1 | Skipped: 1", report)
        self.assertIn(">PASS<", report)
        self.assertIn(">WARN<", report)
        self.assertIn(">FAIL<", report)
        self.assertIn(">SKIP<", report)
        self.assertIn('class="status-warn"', report)
        self.assertIn(".status-warn .status{", report)
        self.assertIn("<style>", report)
        self.assertNotIn("<script", report)
        self.assertNotIn("http://", report)
        self.assertNotIn("https://", report)

    def test_json_contract(self):
        output = render(run(self.root, Contract()), "json")
        self.assertEqual(json.loads(output)["schema"], 1)

    def test_cli_failure_exit_code(self):
        self.contract('schema=1\n[requirements]\nfiles=["missing"]')
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(["doctor", "--project", str(self.root)])
        self.assertEqual(code, 1)

    def test_cli_invalid_config(self):
        with contextlib.redirect_stderr(io.StringIO()):
            code = main(["doctor", "--project", str(self.root), "--config", str(self.root / "absent")])
        self.assertEqual(code, 2)

    def test_cli_strict(self):
        self.contract("schema=1\n[requirements]\nports=[3000]")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["doctor", "--project", str(self.root)]), 0)
            self.assertEqual(main(["doctor", "--project", str(self.root), "--strict"]), 1)


if __name__ == "__main__":
    unittest.main()
