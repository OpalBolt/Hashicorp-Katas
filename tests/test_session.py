import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SESSION_SCRIPT = ROOT / "scripts/session.sh"
AWS_VARS = (
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_REGION",
    "AWS_ENDPOINT_URL",
)
ENV_FIXTURE = """AWS_ACCESS_KEY_ID=test
AWS_SECRET_ACCESS_KEY=test
AWS_REGION=us-east-1
AWS_ENDPOINT_URL=http://localhost:4566
"""
PRINT_ENV = (
    "for v in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION "
    'AWS_ENDPOINT_URL; do printf "%s=%s\\n" "$v" "${!v-unset}"; done'
)
PRINT_ENV_ZSH = (
    "for v in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION "
    'AWS_ENDPOINT_URL; do printf "%s=%s\\n" "$v" "${(P)v-unset}"; done'
)
LIST_KATAS_VARS_ZSH = (
    "print -rl -- ${(k)parameters} | grep -ci '^katas'"
)
skipUnlessZsh = unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.scripts = self.root / "scripts"
        self.bin = self.scripts / "bin"
        self.bin.mkdir(parents=True)
        self.session = self.scripts / "session.sh"
        self.session.write_text(SESSION_SCRIPT.read_text())
        self.write_container_stub("exit 1\n")
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("AWS_", "KATAS_"))
        }

    def write_container_stub(self, body):
        stub = self.scripts / "container.sh"
        stub.write_text("#!/bin/sh\n" + body)

    def write_env(self):
        (self.root / ".env").write_text(ENV_FIXTURE)

    def run_shell(self, shell, body, **extra_env):
        return subprocess.run(
            [shell, "-c", body],
            cwd=self.root,
            env={**self.env, **extra_env},
            text=True,
            capture_output=True,
        )

    def run_bash(self, body, **extra_env):
        return self.run_shell("bash", body, **extra_env)

    def run_zsh(self, body, **extra_env):
        return self.run_shell("zsh", body, **extra_env)

    def run_script(self, shell):
        return subprocess.run(
            [shell, str(self.session)],
            cwd=self.root,
            env=self.env,
            text=True,
            capture_output=True,
        )

    def shells(self):
        return ["bash", "zsh"] if shutil.which("zsh") else ["bash"]

    def print_env(self, shell):
        return PRINT_ENV if shell == "bash" else PRINT_ENV_ZSH

    def test_executing_the_script_prints_the_source_hint(self):
        for shell in self.shells():
            with self.subTest(shell=shell):
                result = self.run_script(shell)

                self.assertEqual(result.returncode, 1)
                self.assertIn("source scripts/session.sh", result.stderr)

    def test_unreadable_containers_return_nonzero_and_keep_the_shell(self):
        body = (
            ". scripts/session.sh; "
            'printf "status=%s\\n" "$?"; echo alive; '
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV}'
        )
        result = self.run_bash(body)

        self.assertIn("mise run setup", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)
        for name in AWS_VARS:
            self.assertIn(f"{name}=unset", result.stdout)
        self.assertNotIn("Katas session active", result.stdout)

    def test_stopped_service_reports_the_setup_hint(self):
        self.write_container_stub(
            'case "$*" in\n'
            '  "compose ps -q") printf "floci-id\\n" ;;\n'
            "  inspect*) printf 'false floci\\n' ;;\n"
            "esac\n"
        )
        body = '. scripts/session.sh; printf "status=%s\\n" "$?"; echo alive'

        result = self.run_bash(body)

        self.assertIn("Service floci is not running", result.stderr)
        self.assertIn("mise run setup", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)

    def test_missing_env_file_reports_the_copy_hint(self):
        body = (
            '. scripts/session.sh; printf "status=%s\\n" "$?"; echo alive; '
            'printf "PATH=%s\\n" "$PATH"'
        )

        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertIn("cp .env.example .env", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)

    def test_source_activates_the_session(self):
        self.write_env()
        body = (
            ". scripts/session.sh; "
            'printf "status=%s\\n" "$?"; '
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV}'
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("status=0", result.stdout)
        self.assertIn("tfw is on PATH", result.stdout)
        self.assertIn("katas-off", result.stdout)
        self.assertIn(f"PATH={self.bin}:{self.env['PATH']}\n", result.stdout)
        self.assertIn("AWS_ACCESS_KEY_ID=test", result.stdout)
        self.assertIn("AWS_SECRET_ACCESS_KEY=test", result.stdout)
        self.assertIn("AWS_REGION=us-east-1", result.stdout)
        self.assertIn("AWS_ENDPOINT_URL=http://localhost:4566", result.stdout)

    def test_sourcing_twice_keeps_one_path_entry(self):
        self.write_env()
        body = ". scripts/session.sh; . scripts/session.sh; " 'printf "%s\\n" "$PATH"'

        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.stdout.count(str(self.bin)), 1, result.stdout)

    def test_katas_off_removes_the_path_entry_and_unsets_the_aws_vars(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; katas-off; "
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV}; '
            "command -v katas-off >/dev/null && echo function=present "
            "|| echo function=gone"
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("katas session off", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)
        self.assertIn("function=gone", result.stdout)
        for name in AWS_VARS:
            self.assertIn(f"{name}=unset", result.stdout)

    def test_katas_off_restores_a_preset_aws_var(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; "
            'printf "active=%s\\n" "$AWS_REGION"; '
            "katas-off >/dev/null; "
            f"{PRINT_ENV}"
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertIn("active=us-east-1", result.stdout)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)
        self.assertIn("AWS_ACCESS_KEY_ID=unset", result.stdout)
        self.assertIn("AWS_ENDPOINT_URL=unset", result.stdout)

    def test_katas_off_restores_after_a_failed_resource(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; "
            "rm .env; "
            '. scripts/session.sh; printf "resource=%s\\n" "$?"; '
            "katas-off; "
            'unset KATAS_SKIP_GATE; '
            'printf "katas_left=%s\\n" "$(compgen -v | grep -ci "^KATAS")"; '
            f"{PRINT_ENV}"
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("resource=1", result.stdout)
        self.assertIn("cp .env.example .env", result.stderr)
        self.assertIn("katas_left=0", result.stdout)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)
        self.assertIn("AWS_ACCESS_KEY_ID=unset", result.stdout)
        self.assertIn("AWS_ENDPOINT_URL=unset", result.stdout)

    def test_activation_survives_a_user_set_u_shell(self):
        self.write_env()
        body = (
            "set -u; . scripts/session.sh >/dev/null; katas-off >/dev/null; "
            'printf "setu=%s\\n" "$AWS_REGION"'
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("setu=eu-west-1", result.stdout)

    def test_activation_works_from_another_directory(self):
        self.write_env()
        (self.root / "elsewhere").mkdir()
        for shell in self.shells():
            with self.subTest(shell=shell):
                body = (
                    f"cd {self.root / 'elsewhere'}; "
                    f". {self.session} >/dev/null; "
                    'printf "path-head=%s\\n" "${PATH%%:*}"; '
                    "printenv AWS_REGION"
                )
                result = self.run_shell(shell, body, KATAS_SKIP_GATE="1")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"path-head={self.bin}", result.stdout)
                self.assertIn("us-east-1", result.stdout)

    def test_env_accepts_export_prefixed_and_commented_lines(self):
        (self.root / ".env").write_text(
            "# AWS_REGION=commented-out\n"
            "export AWS_ACCESS_KEY_ID=test\n"
            "  export AWS_SECRET_ACCESS_KEY=test  \n"
            "export AWS_REGION=us-east-1\r\n"
            "export AWS_ENDPOINT_URL=http://localhost:4566\n"
        )
        body = (
            ". scripts/session.sh >/dev/null; "
            "printenv AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY "
            "AWS_REGION AWS_ENDPOINT_URL"
        )
        for shell in self.shells():
            with self.subTest(shell=shell):
                result = self.run_shell(shell, body, KATAS_SKIP_GATE="1")

                self.assertEqual(
                    result.stdout,
                    "test\ntest\nus-east-1\nhttp://localhost:4566\n",
                    result.stderr,
                )

    def test_repo_root_survives_a_stdout_printing_chpwd_hook(self):
        if not shutil.which("zsh"):
            self.skipTest("zsh is not installed")
        self.write_env()
        body = (
            "chpwd() { print 'Python virtualenv project detected. "
            "Run mkvenv to setup autoswitching'; }; "
            ". scripts/session.sh >/dev/null; "
            'printf "path-head=%s\\n" "${PATH%%:*}"; '
            "printenv AWS_REGION"
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"path-head={self.bin}", result.stdout)
        self.assertIn("us-east-1", result.stdout)

    def test_activation_exports_the_aws_vars_to_child_processes(self):
        self.write_env()
        for shell in self.shells():
            with self.subTest(shell=shell):
                body = (
                    ". scripts/session.sh >/dev/null; "
                    "printenv AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY "
                    "AWS_REGION AWS_ENDPOINT_URL"
                )
                result = self.run_shell(shell, body, KATAS_SKIP_GATE="1")

                self.assertEqual(
                    result.stdout,
                    "test\ntest\nus-east-1\nhttp://localhost:4566\n",
                )

    def test_stopped_service_reports_the_setup_hint_in_zsh(self):
        if not shutil.which("zsh"):
            self.skipTest("zsh is not installed")
        self.write_container_stub(
            'case "$*" in\n'
            '  "compose ps -q") printf "floci-id\\n" ;;\n'
            "  inspect*) printf 'false floci\\n' ;;\n"
            "esac\n"
        )
        body = '. scripts/session.sh; printf "status=%s\\n" "$?"; echo alive'

        result = self.run_zsh(body)

        self.assertIn("Service floci is not running", result.stderr)
        self.assertIn("mise run setup", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)

    def test_katas_off_keeps_an_unexported_preset_aws_var_unexported(self):
        self.write_env()
        body = (
            "AWS_REGION=eu-west-1; "
            ". scripts/session.sh >/dev/null; "
            "katas-off >/dev/null; "
            'printf "declare=%s\\n" "$(declare -p AWS_REGION)"; '
            f"{PRINT_ENV}"
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)
        self.assertIn("declare -- AWS_REGION", result.stdout)

    def test_katas_off_restores_an_exported_preset_aws_var_exported(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; katas-off >/dev/null; "
            'printf "declare=%s\\n" "$(declare -p AWS_REGION)"; '
            'env | grep "^AWS_REGION=" || echo not-exported'
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("declare -x AWS_REGION", result.stdout)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)

    def test_resourcing_and_katas_off_keep_the_original_aws_region(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; "
            'printf "first=%s\\n" "$AWS_REGION"; '
            ". scripts/session.sh >/dev/null; "
            'printf "second=%s\\n" "$AWS_REGION"; '
            "katas-off >/dev/null; "
            'printf "restored=%s\\n" "$AWS_REGION"'
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("first=us-east-1", result.stdout)
        self.assertIn("second=us-east-1", result.stdout)
        self.assertIn("restored=eu-west-1", result.stdout)

    def test_env_missing_a_key_fails_and_exports_nothing(self):
        fixture = ENV_FIXTURE.replace("AWS_REGION=us-east-1\n", "")
        (self.root / ".env").write_text(fixture)
        body = (
            ". scripts/session.sh; "
            'printf "status=%s\\n" "$?"; echo alive; '
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV}'
        )
        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertIn("is missing: AWS_REGION", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)
        for name in AWS_VARS:
            self.assertIn(f"{name}=unset", result.stdout)

    def test_env_export_line_parses_and_absent_keys_still_error(self):
        fixture = ENV_FIXTURE.replace(
            "AWS_ENDPOINT_URL=http://localhost:4566", ""
        ).replace(
            "AWS_REGION=us-east-1", "export AWS_REGION=us-east-1"
        )
        (self.root / ".env").write_text(fixture)
        body = '. scripts/session.sh; printf "status=%s\\n" "$?"; echo alive'
        result = self.run_bash(body, KATAS_SKIP_GATE="1")

        self.assertIn("is missing: AWS_ENDPOINT_URL", result.stderr)
        self.assertNotIn("AWS_REGION", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)

    def test_a_shell_without_bash_or_zsh_gets_the_refusal_hint(self):
        self.write_env()
        body = (
            "unset BASH_VERSION ZSH_VERSION; "
            '. scripts/session.sh; printf "status=%s\\n" "$?"; echo alive'
        )
        for shell in ("sh", "bash"):
            with self.subTest(shell=shell):
                result = self.run_shell(shell, body, KATAS_SKIP_GATE="1")

                self.assertIn("needs bash or zsh", result.stderr)
                self.assertIn("status=1", result.stdout)
                self.assertIn("alive", result.stdout)

    def test_katas_off_removes_the_path_entry_from_any_position(self):
        self.write_env()
        for shell in self.shells():
            for placement in (
                "{bin}:/usr/bin:/bin",
                "/usr/bin:{bin}:/bin",
                "/usr/bin:/bin:{bin}",
            ):
                with self.subTest(shell=shell, placement=placement):
                    path = placement.format(bin=self.bin)
                    body = (
                        f'PATH="{path}"; . scripts/session.sh >/dev/null; '
                        f'PATH="{path}"; katas-off >/dev/null; printf "%s\\n" "$PATH"'
                    )

                    result = self.run_shell(shell, body, KATAS_SKIP_GATE="1")

                    self.assertEqual(result.stdout, "/usr/bin:/bin\n", result.stderr)

    def test_env_values_stay_inert_data(self):
        (self.root / ".env").write_text(
            "AWS_ACCESS_KEY_ID=$(touch pwned)\n"
            "AWS_SECRET_ACCESS_KEY=`touch pwned2`\n"
            "AWS_REGION=x; touch pwned3\n"
            "AWS_ENDPOINT_URL=http://localhost:4566\n"
        )
        for shell in self.shells():
            with self.subTest(shell=shell):
                body = ". scripts/session.sh >/dev/null; " + self.print_env(shell)
                result = self.run_shell(shell, body, KATAS_SKIP_GATE="1")

                self.assertIn("AWS_ACCESS_KEY_ID=$(touch pwned)", result.stdout)
                self.assertIn("AWS_SECRET_ACCESS_KEY=`touch pwned2`", result.stdout)
                self.assertIn("AWS_REGION=x; touch pwned3", result.stdout)
                self.assertEqual(sorted(p.name for p in self.root.glob("pwned*")), [])

    @skipUnlessZsh
    def test_zsh_source_activates_the_session(self):
        self.write_env()
        body = (
            ". scripts/session.sh; "
            'printf "status=%s\\n" "$?"; '
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV_ZSH}'
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("status=0", result.stdout)
        self.assertIn("tfw is on PATH", result.stdout)
        self.assertIn("katas-off", result.stdout)
        self.assertIn(f"PATH={self.bin}:{self.env['PATH']}\n", result.stdout)
        self.assertIn("AWS_ACCESS_KEY_ID=test", result.stdout)
        self.assertIn("AWS_SECRET_ACCESS_KEY=test", result.stdout)
        self.assertIn("AWS_REGION=us-east-1", result.stdout)
        self.assertIn("AWS_ENDPOINT_URL=http://localhost:4566", result.stdout)

    @skipUnlessZsh
    def test_zsh_sourcing_twice_keeps_one_path_entry(self):
        self.write_env()
        body = ". scripts/session.sh; . scripts/session.sh; " 'printf "%s\\n" "$PATH"'

        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.stdout.count(str(self.bin)), 1, result.stdout)

    @skipUnlessZsh
    def test_zsh_katas_off_removes_the_path_entry_and_unsets_the_aws_vars(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; katas-off; "
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV_ZSH}; '
            "whence katas-off >/dev/null 2>&1 && echo function=present "
            "|| echo function=gone"
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("katas session off", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)
        self.assertIn("function=gone", result.stdout)
        for name in AWS_VARS:
            self.assertIn(f"{name}=unset", result.stdout)

    @skipUnlessZsh
    def test_zsh_katas_off_keeps_an_unexported_preset_aws_var_unexported(self):
        self.write_env()
        body = (
            "AWS_REGION=eu-west-1; "
            ". scripts/session.sh >/dev/null; "
            "katas-off >/dev/null; "
            'printf "declare=%s\\n" "$(typeset -p AWS_REGION)"; '
            f"{PRINT_ENV_ZSH}"
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)
        self.assertIn("declare=typeset AWS_REGION=eu-west-1", result.stdout)

    @skipUnlessZsh
    def test_zsh_katas_off_restores_an_exported_preset_aws_var_exported(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; katas-off >/dev/null; "
            'printf "declare=%s\\n" "$(typeset -p AWS_REGION)"; '
            'env | grep "^AWS_REGION=" || echo not-exported'
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("declare=export AWS_REGION=eu-west-1", result.stdout)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)

    @skipUnlessZsh
    def test_zsh_katas_off_restores_after_a_failed_resource(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; "
            "rm .env; "
            '. scripts/session.sh; printf "resource=%s\\n" "$?"; '
            "katas-off; "
            "unset KATAS_SKIP_GATE; "
            f'printf "katas_left=%s\\n" "$({LIST_KATAS_VARS_ZSH})"; '
            f"{PRINT_ENV_ZSH}"
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("resource=1", result.stdout)
        self.assertIn("cp .env.example .env", result.stderr)
        self.assertIn("katas_left=0", result.stdout)
        self.assertIn("AWS_REGION=eu-west-1", result.stdout)
        self.assertIn("AWS_ACCESS_KEY_ID=unset", result.stdout)
        self.assertIn("AWS_ENDPOINT_URL=unset", result.stdout)

    @skipUnlessZsh
    def test_zsh_resourcing_and_katas_off_keep_the_original_aws_region(self):
        self.write_env()
        body = (
            ". scripts/session.sh >/dev/null; "
            'printf "first=%s\\n" "$AWS_REGION"; '
            ". scripts/session.sh >/dev/null; "
            'printf "second=%s\\n" "$AWS_REGION"; '
            "katas-off >/dev/null; "
            'printf "restored=%s\\n" "$AWS_REGION"'
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1", AWS_REGION="eu-west-1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("first=us-east-1", result.stdout)
        self.assertIn("second=us-east-1", result.stdout)
        self.assertIn("restored=eu-west-1", result.stdout)

    @skipUnlessZsh
    def test_zsh_missing_env_file_reports_the_copy_hint(self):
        body = (
            '. scripts/session.sh; printf "status=%s\\n" "$?"; echo alive; '
            'printf "PATH=%s\\n" "$PATH"'
        )

        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertIn("cp .env.example .env", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)

    @skipUnlessZsh
    def test_zsh_env_missing_a_key_fails_and_exports_nothing(self):
        fixture = ENV_FIXTURE.replace("AWS_REGION=us-east-1\n", "")
        (self.root / ".env").write_text(fixture)
        body = (
            ". scripts/session.sh; "
            'printf "status=%s\\n" "$?"; echo alive; '
            f'printf "PATH=%s\\n" "$PATH"; {PRINT_ENV_ZSH}'
        )
        result = self.run_zsh(body, KATAS_SKIP_GATE="1")

        self.assertIn("is missing: AWS_REGION", result.stderr)
        self.assertIn("status=1", result.stdout)
        self.assertIn("alive", result.stdout)
        self.assertIn(f"PATH={self.env['PATH']}\n", result.stdout)
        for name in AWS_VARS:
            self.assertIn(f"{name}=unset", result.stdout)


if __name__ == "__main__":
    unittest.main()
