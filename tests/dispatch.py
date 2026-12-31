import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


DISPATCH = Path(__file__).resolve().parents[1] / "OpenPipeline" / "dispatch.py"
WORKER = """
import os, sys, time
from pathlib import Path
started, finish, done = map(Path, sys.argv[1:])
marker = Path(os.environ["OPENPIPELINE_DISPATCH_MARKER"])
marker.touch()
started.touch()
while not finish.exists():
    time.sleep(0.02)
marker.unlink()
done.touch()
"""


class DispatchTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.one = self.root / "one"
        self.two = self.root / "two"
        self.one.mkdir()
        self.two.mkdir()
        self.env = dict(
            os.environ, OPENPIPELINE_DISPATCH_DB=str(self.root / "dispatch.sqlite3"),
            TMPDIR=str(self.root), TEMP=str(self.root), TMP=str(self.root),
        )

    def command(self, repo, *args):
        return [sys.executable, str(DISPATCH), repo, *map(str, args)]

    def run_dispatch(self, workspace, *args, repo="Owner/Repo"):
        return subprocess.run(
            self.command(repo, *args), cwd=workspace, env=self.env,
            capture_output=True, text=True, timeout=20,
        )

    def wait_for(self, path):
        for _ in range(500):
            if path.exists():
                return
            time.sleep(0.02)
        self.fail(f"worker did not create {path.name}")

    def launch(self):
        started, finish, done = [self.root / name for name in ("started", "finish", "done")]
        process = subprocess.Popen(
            self.command("Owner/Repo", "run", 42, sys.executable, "-c", WORKER, started, finish, done),
            cwd=self.one, env=self.env,
        )

        def finish_worker():
            finish.touch()
            if process.poll() is None:
                process.wait(timeout=10)
            if started.exists():
                self.wait_for(done)

        self.addCleanup(finish_worker)
        self.wait_for(started)
        return process, finish, done

    def test_one_run_per_issue_and_per_checkout(self):
        process, finish, _ = self.launch()
        quick = [sys.executable, "-c", "print('launched')"]
        duplicate = self.run_dispatch(self.two, "run", 42, *quick, repo="owner/repo")
        self.assertEqual(duplicate.returncode, 75, duplicate)
        self.assertNotIn("launched", duplicate.stdout)
        self.assertEqual(self.run_dispatch(self.one, "run", 43, *quick).returncode, 75)
        self.assertEqual(self.run_dispatch(self.two, "run", 43, *quick).returncode, 0)
        finish.touch()
        self.assertEqual(process.wait(timeout=10), 0)
        self.assertEqual(self.run_dispatch(self.two, "run", 42, *quick).returncode, 0)

    def test_killed_supervisor_fails_closed(self):
        process, finish, done = self.launch()
        process.kill()
        process.wait(timeout=10)
        quick = [sys.executable, "-c", "print('launched')"]
        self.assertEqual(self.run_dispatch(self.two, "run", 42, *quick).returncode, 75)
        record, = json.loads(self.run_dispatch(self.two, "list").stdout)
        self.assertEqual(record["issue"], 42)
        self.assertNotEqual(self.run_dispatch(self.two, "recover", 42, "wrong-token").returncode, 0)
        finish.touch()
        self.wait_for(done)
        self.assertEqual(self.run_dispatch(self.two, "recover", 42, record["token"]).returncode, 0)
        self.assertEqual(self.run_dispatch(self.two, "run", 42, *quick).returncode, 0)

    def test_worker_exit_without_confirmation_keeps_reservation(self):
        interrupt = [
            sys.executable, "-c",
            "import os; from pathlib import Path; Path(os.environ['OPENPIPELINE_DISPATCH_MARKER']).touch(); raise SystemExit(137)",
        ]
        result = self.run_dispatch(self.one, "run", 42, *interrupt)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.run_dispatch(self.two, "run", 42, *interrupt).returncode, 75)


if __name__ == "__main__":
    unittest.main()
