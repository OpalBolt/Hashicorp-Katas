import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TFW = ROOT / "scripts/bin/tfw"
ENTRY_KEYS = {"ts", "cwd", "tool", "args", "exit", "duration_ms", "output"}
LONG_FILLER = 70000
END_MARKER = "END-MARKER"


class CaptureWrapperTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        stub = f"""#!/bin/sh
if [ "${{STUB_LONG:-0}}" = 1 ]; then
  i=0
  while [ "$i" -lt {LONG_FILLER // 100} ]; do
    printf '%0100s' ''
    i=$((i + 1))
  done
  printf '{END_MARKER}\\n'
  exit 0
fi
printf 'stub output %s\\n' "$*"
printf 'stub stderr\\n' >&2
exit "${{STUB_EXIT:-0}}"
"""
        for name in ("terraform", "aws"):
            executable = self.bin / name
            executable.write_text(stub)
            executable.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
        }

    def slice_folder(self, name="01-x"):
        folder = self.root / "submissions" / "terraform" / name
        code = folder / "code"
        code.mkdir(parents=True)
        return folder, code

    def run_tfw(self, args, cwd, **extra_env):
        return subprocess.run(
            [str(TFW), *args],
            cwd=cwd,
            env={**self.env, **extra_env},
            text=True,
            capture_output=True,
        )

    def entries(self, folder):
        log = folder / "evidence" / "capture.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def test_records_entry_for_command_inside_a_slice_folder(self):
        folder, code = self.slice_folder()

        result = self.run_tfw(["plan"], code)

        self.assertEqual(result.returncode, 0, result.stderr)
        [entry] = self.entries(folder)
        self.assertEqual(set(entry), ENTRY_KEYS)
        self.assertEqual(entry["cwd"], str(code))
        self.assertEqual(entry["tool"], "terraform")
        self.assertEqual(entry["args"], ["plan"])
        self.assertEqual(entry["exit"], 0)
        self.assertIsInstance(entry["duration_ms"], int)
        self.assertIn("stub output plan", entry["output"])
        self.assertIn("stub stderr", entry["output"])
        self.assertRegex(entry["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_records_a_slice_directly_under_submissions(self):
        capstone = self.root / "submissions" / "capstone"
        code = capstone / "code" / "mossvale-supply" / "terraform"
        code.mkdir(parents=True)

        self.run_tfw(["plan"], code)

        [entry] = self.entries(capstone)
        self.assertEqual(entry["cwd"], str(code))

    def test_records_missing_terraform_as_exit_127(self):
        folder, code = self.slice_folder()
        bare = self.root / "bare"
        bare.mkdir()
        (bare / "python3").symlink_to(sys.executable)

        result = self.run_tfw(["plan"], code, PATH=str(bare))

        self.assertEqual(result.returncode, 127)
        [entry] = self.entries(folder)
        self.assertEqual(entry["exit"], 127)

    def test_non_executable_terraform_exits_126(self):
        folder, code = self.slice_folder()
        bare = self.root / "bare"
        bare.mkdir()
        (bare / "python3").symlink_to(sys.executable)
        terraform = bare / "terraform"
        terraform.write_text("#!/bin/sh\n")
        terraform.chmod(0o644)

        result = self.run_tfw(["plan"], code, PATH=str(bare))

        self.assertEqual(result.returncode, 126)
        self.assertIn("tfw: terraform is not executable", result.stderr)
        [entry] = self.entries(folder)
        self.assertEqual(entry["exit"], 126)
        self.assertNotIn("Traceback", result.stderr)

    def test_streams_tool_output_to_the_terminal(self):
        _, code = self.slice_folder()

        result = self.run_tfw(["plan"], code)

        self.assertIn("stub output plan", result.stdout)
        self.assertIn("stub stderr", result.stdout)

    def test_propagates_exit_code_and_records_failure(self):
        folder, code = self.slice_folder()

        result = self.run_tfw(["apply"], code, STUB_EXIT="3")

        self.assertEqual(result.returncode, 3)
        [entry] = self.entries(folder)
        self.assertEqual(entry["exit"], 3)

    def test_creates_evidence_folder_when_missing(self):
        folder, code = self.slice_folder()
        self.assertFalse((folder / "evidence").exists())

        self.run_tfw(["init"], code)

        self.assertTrue((folder / "evidence/capture.jsonl").exists())
        self.assertEqual(len(self.entries(folder)), 1)

    def test_log_write_failure_keeps_exit_code(self):
        folder, code = self.slice_folder()
        evidence = folder / "evidence"
        evidence.mkdir()
        evidence.chmod(0o500)
        self.addCleanup(evidence.chmod, 0o700)

        result = self.run_tfw(["apply"], code, STUB_EXIT="3")

        self.assertEqual(result.returncode, 3)
        self.assertIn("tfw: cannot write capture log:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_appends_one_line_per_command(self):
        folder, code = self.slice_folder()

        self.run_tfw(["init"], code)
        self.run_tfw(["plan"], code, STUB_EXIT="2")

        lines = (folder / "evidence/capture.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 2)
        first, second = (json.loads(line) for line in lines)
        self.assertEqual(first["args"], ["init"])
        self.assertEqual(first["exit"], 0)
        self.assertEqual(second["args"], ["plan"])
        self.assertEqual(second["exit"], 2)

    def test_runs_without_recording_outside_a_slice_folder(self):
        outside = self.root / "elsewhere"
        outside.mkdir()

        result = self.run_tfw(["plan"], outside, STUB_EXIT="3")

        self.assertEqual(result.returncode, 3)
        self.assertIn("not inside a submissions slice folder", result.stderr)
        self.assertIn("stub output plan", result.stdout)
        self.assertEqual(list(self.root.rglob("capture.jsonl")), [])

    def test_does_not_record_from_a_track_folder(self):
        for name in ("terraform", "vault", "terraform-vault", "adversary"):
            with self.subTest(name=name):
                track = self.root / "submissions" / name
                track.mkdir(parents=True)

                result = self.run_tfw(["plan"], track, STUB_EXIT="3")

                self.assertEqual(result.returncode, 3)
                self.assertIn("not inside a submissions slice folder", result.stderr)
                self.assertEqual(list(self.root.rglob("capture.jsonl")), [])

    def test_denied_commands_run_but_are_not_recorded(self):
        cases = (
            (["state", "pull"], "raw state"),
            (["state", "show", "some.addr"], "raw state"),
            (["console"], "console"),
            (["plan", "-json"], "sensitive"),
            (["plan", "--json"], "sensitive"),
            (["plan", "-json=true"], "sensitive"),
            (["plan", "--json=true"], "sensitive"),
        )
        for args, reason in cases:
            with self.subTest(args=args):
                folder, code = self.slice_folder("-".join(args).replace(".", "-"))

                result = self.run_tfw(args, code)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"stub output {' '.join(args)}", result.stdout)
                self.assertIn(reason, result.stderr)
                self.assertFalse((folder / "evidence/capture.jsonl").exists())

    def test_dispatches_aws_tool_and_records_it(self):
        folder, code = self.slice_folder()

        result = self.run_tfw(["aws", "s3", "ls"], code)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("stub output s3 ls", result.stdout)
        [entry] = self.entries(folder)
        self.assertEqual(entry["tool"], "aws")
        self.assertEqual(entry["args"], ["s3", "ls"])

    def test_explicit_terraform_tool_keeps_its_args(self):
        folder, code = self.slice_folder()

        result = self.run_tfw(["terraform", "plan"], code)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("stub output plan", result.stdout)
        [entry] = self.entries(folder)
        self.assertEqual(entry["tool"], "terraform")
        self.assertEqual(entry["args"], ["plan"])

    def test_bare_command_defaults_to_terraform(self):
        folder, code = self.slice_folder()

        result = self.run_tfw(["plan"], code)

        self.assertEqual(result.returncode, 0, result.stderr)
        [entry] = self.entries(folder)
        self.assertEqual(entry["tool"], "terraform")
        self.assertEqual(entry["args"], ["plan"])

    def test_aws_outside_a_slice_folder_records_nothing(self):
        outside = self.root / "elsewhere"
        outside.mkdir()

        result = self.run_tfw(["aws", "s3", "ls"], outside, STUB_EXIT="3")

        self.assertEqual(result.returncode, 3)
        self.assertIn("not inside a submissions slice folder", result.stderr)
        self.assertIn("stub output s3 ls", result.stdout)
        self.assertEqual(list(self.root.rglob("capture.jsonl")), [])

    def test_terraform_denylist_does_not_apply_to_aws(self):
        folder, code = self.slice_folder()

        result = self.run_tfw(["aws", "state", "pull"], code)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("stub output state pull", result.stdout)
        self.assertNotIn("not recording this command", result.stderr)
        [entry] = self.entries(folder)
        self.assertEqual(entry["tool"], "aws")
        self.assertEqual(entry["args"], ["state", "pull"])

    def test_truncates_long_output(self):
        folder, code = self.slice_folder()

        self.run_tfw(["apply"], code, STUB_LONG="1")

        [entry] = self.entries(folder)
        output = entry["output"]
        tail = f"{END_MARKER}\n"
        marker = f"... [truncated {LONG_FILLER + len(tail) - 65536} chars]\n"
        self.assertTrue(output.startswith(marker), output[:80])
        self.assertTrue(output.endswith(tail), output[-80:])
        self.assertEqual(len(output), len(marker) + 65536)

    def test_interrupt_records_exit_130(self):
        folder, code = self.slice_folder()
        loader = importlib.machinery.SourceFileLoader("tfw", str(TFW))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        tfw = importlib.util.module_from_spec(spec)
        loader.exec_module(tfw)

        def interrupt(args):
            raise KeyboardInterrupt

        tfw.run = interrupt
        previous = Path.cwd()
        os.chdir(code)
        self.addCleanup(os.chdir, previous)

        self.assertEqual(tfw.main(["tfw", "plan"]), 130)
        [entry] = self.entries(folder)
        self.assertEqual(entry["exit"], 130)


if __name__ == "__main__":
    unittest.main()
