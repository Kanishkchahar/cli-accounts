"""End-to-end checks using disposable homes and fake vendor CLIs."""

import base64
import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAKE = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
if Path(sys.argv[0]).name == "codex":
    if not args or args == ["resume"]:
        root = Path.home() / ".codex"
        assert (root / "auth.json").read_bytes() == (root / "accounts/2.json").read_bytes()
        print("launched codex 2", *args)
    elif args[0] == "login":
        if "CANCEL" in os.environ:
            sys.exit(12)
        assert 'cli_auth_credentials_store="file"' in args
        (Path(os.environ["CODEX_HOME"]) / "auth.json").write_text(
            json.dumps({"OPENAI_API_KEY": "fixture-" + str(os.getpid())}))
    else:
        assert args == ["app-server", "daemon", "restart"]
        if "FAIL_RESTART" in os.environ:
            sys.exit(12)
        root = Path.home() / ".codex"
        (root / "daemon-login").write_bytes((root / "auth.json").read_bytes())
        print("restarted")
    sys.exit()
home = Path.home()
session = home / "mock-login"
if home.name != "host":
    assert os.environ["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"] == "1"
    assert os.environ["XDG_CONFIG_HOME"] == str(home / ".config")
    assert home.stat().st_mode & 0o777 == 0o700
if args == ["login", "--status"]:
    if not session.exists():
        sys.exit("Error: not signed in")
    if "NO_EMAIL" in os.environ:
        print("Signed in with another method.")
    else:
        print(f"Signed in as user+{session.read_text()}@example.org (Google OAuth).",
              file=sys.stderr if "TO_STDERR" in os.environ else sys.stdout)
elif args[0:1] == ["login"]:
    if "CANCEL" in os.environ:
        sys.exit(12)
    if "TEST_BROWSER" in os.environ and args == ["login"]:
        import subprocess
        subprocess.run(["xdg-open", "https://example.org/?a=1&b=2"], check=True)
    session.write_text(home.name)
elif args[:1] == ["usage"] and "QUOTA" in os.environ:
    print(os.environ["QUOTA"])
elif not args and "CHECK_LAUNCH" in os.environ:
    print("launched agy", session.read_text())
else:
    print(session.read_text(), *args)
"""


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "host"
        self.bin = self.home / ".local/bin"
        self.bin.mkdir(parents=True)
        self.data = self.home / ".local/share/agy-use"
        self.codex = self.home / ".codex"
        self.codex.mkdir()
        self.env = {
            "HOME": str(self.home),
            "SHELL": "/bin/zsh",
            "PATH": f"{self.data}/bin:{self.bin}:{Path(sys.executable).parent}:/usr/bin:/bin",
            "TMPDIR": tmp.name,
        }
        for name in ("codex", "agy"):
            file = self.bin / name
            file.write_text(FAKE)
            file.chmod(0o755)
        (self.home / "mock-login").write_text("1")

    def call(self, program, *args, stdin="", fail=False, **env):
        process = subprocess.run(
            [ROOT / "setup" if program == "setup" else program, *args],
            cwd=self.home,
            env=self.env | env,
            timeout=15,
            input=stdin,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(process.returncode != 0, fail, (program, args, process))
        return process.stdout.strip()

    def test_install(self):
        self.call("setup", "install")
        self.call("setup", "install")
        self.assertEqual((self.home / ".zshrc").read_text().count("# cli-accounts"), 1)
        self.assertEqual((self.bin / "agy").read_text(), FAKE)
        self.assertEqual(self.call("agy", "--version"), "1 --version")
        self.assertEqual(
            self.call("agy-use", "list"), "* 1  user+1@example.org (active)"
        )
        self.assertIn("No saved", self.call("codex-use", "list"))

    def test_no_overwrite(self):
        old = self.bin / "codex-use"
        old.write_text("keep this")
        self.call("setup", "install", "codex", "--shell", "none")
        self.assertEqual(old.read_text(), "keep this")
        self.assertFalse((self.home / ".zshrc").exists())
        self.call("setup", "install", "codex", "--replace", "--shell", "bash")
        self.assertTrue((self.home / ".bashrc").exists())
        (backup,) = (self.home / ".local/share/cli-accounts-backups").iterdir()
        self.assertEqual(backup.read_text(), "keep this")
        self.assertEqual(old.read_bytes(), (ROOT / "bin/codex-use").read_bytes())

    def test_guided(self):
        (self.codex / "auth.json").write_text('{"OPENAI_API_KEY":"fixture"}')
        self.call("setup", stdin="both\n2 3\n1\n2\n")
        self.assertIn("3", self.call("agy-use", "list"))
        self.assertIn("* 1  API key (active)", self.call("codex-use", "list"))
        self.assertIn("2", self.call("codex-use", "list"))

    def test_agy(self):
        self.call("setup", "install", "agy")
        self.call("setup", "add", "agy", "2", "3", "4", "5")
        self.assertEqual(self.call("agy"), "1")
        self.call("agy-use", "4")
        self.assertEqual(self.call("agy", "models"), "4 models")
        self.assertEqual(self.call("agy-use", "quota").count("usage"), 5)
        self.call("agy-use", "save", "work")
        self.assertIn("4 server restart", self.call("agy-use", "work", "--restart"))
        self.call("agy-use", "login", "4", fail=True)
        self.call("agy-use", "login", "6", CANCEL="1", fail=True)
        self.assertNotIn("6", self.call("agy-use", "list"))
        (self.data / "profiles/3/mock-login").unlink()
        self.call("agy-use", "3", fail=True)
        self.assertEqual(self.call("agy"), "4")
        self.call("agy-use", "1")
        self.assertEqual(self.call("agy"), "1")

    def test_switch_then_launch_with_native_commands(self):
        self.call("setup", "install")
        for tool in ("agy", "codex"):
            helper = tool + "-use"
            self.call("setup", "add", tool, "2")
            output = self.call(
                "script", "-qec", f"{helper} 2", "/dev/null", CHECK_LAUNCH="1"
            )
            self.assertIn("Selected profile 2", output)
            self.assertNotIn("launched", output)
            self.assertIn("* 2", self.call(helper, "list"))
            self.assertNotIn("launched", self.call(helper, "2", CHECK_LAUNCH="1"))
            self.assertIn(f"launched {tool} 2", self.call(tool, CHECK_LAUNCH="1"))
            self.call(helper, "2", "--resume", fail=True)
        self.assertEqual(self.call("agy", "agentview"), "2 agentview")
        self.assertEqual(self.call("agy", "--continue"), "2 --continue")
        self.assertEqual(self.call("codex", "resume"), "launched codex 2 resume")

    def test_removed_switch_only_flag_preserves_selection(self):
        self.call("setup", "install")
        for tool in ("agy", "codex"):
            with self.subTest(tool=tool):
                helper = tool + "-use"
                self.call("setup", "add", tool, "2", "3")
                self.call(helper, "2")
                self.call(helper, "3", "--switch-only", fail=True)
                self.assertIn("* 2", self.call(helper, "list"))

    def test_shell_opened_before_install(self):
        self.call("setup", "install", "agy")
        self.call("agy-use", "login", "2")
        stale = self.env | {"PATH": f"{self.bin}:/usr/bin:/bin"}
        switch = subprocess.run(
            ["agy-use", "2"], env=stale, text=True, capture_output=True, check=True
        )
        self.assertIn("Open a new terminal", switch.stderr)
        self.assertEqual(self.call("agy", **stale), "1")
        self.call("agy-use", "run", fail=True, **stale)
        self.assertEqual(self.call("agy"), "2")

    def test_browser_uses_desktop_home(self):
        self.call("setup", "install", "agy")
        opener = self.bin / "xdg-open"
        opener.write_text("""#!/usr/bin/env python3
from pathlib import Path
import os, sys
assert Path.home().name == "host"
assert os.environ["XDG_CONFIG_HOME"] == str(Path.home() / "desktop's settings")
assert os.environ["BROWSER"] == "original-browser"
assert not any(key in os.environ for key in
               ["XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "AGY_CLI_FORCE_FILE_TOKEN_STORAGE"])
assert sys.argv[1:] == ["https://example.org/?a=1&b=2"]
(Path.home() / "opened").touch()
""")
        opener.chmod(0o755)
        desktop = {
            "TEST_BROWSER": "1",
            "BROWSER": "original-browser",
            "XDG_CONFIG_HOME": str(self.home / "desktop's settings"),
        }
        self.call("agy-use", "login", "2", **desktop)
        opened = self.home / "opened"
        self.assertTrue(opened.exists())
        self.assertEqual((self.home / "mock-login").read_text(), "1")
        self.assertEqual((self.data / "profiles/2/mock-login").read_text(), "2")
        self.assertFalse(list(self.data.glob("agy-browser-*")))
        opened.unlink()
        self.call("agy-use", "login", "3", "--no-browser", **desktop)
        self.assertFalse(opened.exists())
        self.call("agy-use", "2")
        self.call("agy", "login", **desktop)
        self.assertTrue(opened.exists())

    def test_agy_email(self):
        self.call("setup", "install", "agy")
        self.call("setup", "add", "agy", "2")
        self.call("agy-use", "2")
        self.call("agy-use", "save", "work")
        for command in ("list", "quota"):
            output = self.call("agy-use", command, TO_STDERR="1")
            self.assertIn("1  user+1@example.org", output)
            self.assertIn("* 2  user+2@example.org (active) [work]", output)
        self.assertNotIn("user+1@", self.call("agy-use", "quota", "work"))
        self.assertIn("email unavailable", self.call("agy-use", "ls", NO_EMAIL="1"))
        (self.home / "mock-login").unlink()
        self.assertIn("1  signed out", self.call("agy-use", "list"))

    def test_one_line_per_agy_profile(self):
        self.call("setup", "install", "agy")
        self.call("setup", "add", "agy", "2")
        quota = "Gemini Models\tWeekly Limit Remaining\t0%\t2000-01-01T00:00:00Z"
        rows = self.call("agy-use", "quota", QUOTA=quota).splitlines()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].index("Weekly"), rows[1].index("Weekly"))
        self.assertIn("Weekly left   0% (reset due)", rows[0])
        self.assertNotIn("Gemini Models", rows[0])
        output = self.call(
            "agy-use",
            "status",
            "1",
            QUOTA=quota + "\nGemini Models\tDaily Limit Remaining\t80%",
        )
        self.assertEqual(len(output.splitlines()), 1)
        self.assertIn(" | Daily left  80%", output)

    def test_agy_structured_monthly_and_multiple_groups(self):
        self.call("setup", "install", "agy")
        groups = [
            {
                "name": "Gemini Models",
                "buckets": [{"window": "monthly", "remaining_fraction": 0.9886}],
            },
            {
                "name": "Other",
                "buckets": [{"window": "five_hour", "remaining_fraction": 0.005}],
            },
        ]
        message = json.dumps({"command": {"data": {"groups": groups}}})
        out = self.call("agy-use", "quota", QUOTA=message)
        self.assertIn("Monthly left  99% | Other 5h left  <1%", out)
        self.assertNotIn("Weekly", out)

    def test_codex_email_and_sort(self):
        self.call("setup", "install", "codex")
        accounts = self.codex / "accounts"
        accounts.mkdir()
        for name in ("10", "2"):
            raw = json.dumps({"email": f"user{name}@example.org"}).encode()
            payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
            (accounts / f"{name}.json").write_text(
                json.dumps({"tokens": {"id_token": f"x.{payload}.y"}})
            )
        self.call("codex-use", "2")
        rows = self.call("codex-use", "list").splitlines()
        self.assertEqual(
            rows, ["* 2   user2@example.org (active)", "  10  user10@example.org"]
        )
        self.assertIn(
            "user2@example.org", self.call("codex-use", "quota", "2", fail=True)
        )

    def test_codex_switch_refreshes_daemon(self):
        self.call("setup", "install", "codex")
        self.call("setup", "add", "codex", "1", "2")
        self.call("codex-use", "alias", "2", "work")
        daemon = self.codex / "daemon-login"
        active = self.codex / "auth.json"
        self.assertFalse(daemon.exists())
        output = self.call("codex-use", "2")
        self.assertEqual(output.count("restarted"), 1)
        self.assertEqual(
            daemon.read_bytes(), (self.codex / "accounts/2.json").read_bytes()
        )
        self.assertIn("--no-restart", self.call("codex-use", "completion", "work"))
        self.call("codex-use", "1", "--no-restart")
        self.assertNotEqual(daemon.read_bytes(), active.read_bytes())
        self.call("codex-use", "1")
        self.assertEqual(daemon.read_bytes(), active.read_bytes())
        self.call("codex-use", "work", FAIL_RESTART="1", fail=True)
        self.assertEqual(
            active.read_bytes(), (self.codex / "accounts/2.json").read_bytes()
        )
        self.assertNotEqual(daemon.read_bytes(), active.read_bytes())
        self.call("codex-use", "work")
        self.assertEqual(daemon.read_bytes(), active.read_bytes())

    def test_codex(self):
        self.call("setup", "install", "codex")
        self.call("setup", "add", "codex", "1", "2", "3", "4", "5")
        active = self.codex / "auth.json"
        self.assertFalse(active.exists())
        self.call("codex-use", "2")
        self.assertEqual(active.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.codex / "accounts").stat().st_mode & 0o777, 0o700)
        self.assertIn("* 2  API key (active)", self.call("codex-use", "list"))
        saved = active.read_bytes()
        self.call("codex-use", "login", "2", fail=True)
        self.call("codex-use", "login", "2", "--replace", CANCEL="1", fail=True)
        self.assertEqual((self.codex / "accounts/2.json").read_bytes(), saved)
        self.assertIn("restarted", self.call("codex-use", "1", "--restart"))
        self.assertNotEqual(active.read_bytes(), saved)
        self.call("codex-use", "save", "work", fail=True)
        self.assertFalse((self.codex / "accounts/work.json").exists())
        self.call("codex-use", "alias", "1", "work")
        self.assertIn("[work]", self.call("codex-use", "list"))

    def test_codex_login_replace_updates_active(self):
        self.call("setup", "install", "codex")
        self.call("setup", "add", "codex", "1", "2")
        active = self.codex / "auth.json"
        self.call("codex-use", "1", "--no-restart")
        old = active.read_bytes()
        self.call("codex-use", "login", "1", "--replace")
        updated = (self.codex / "accounts/1.json").read_bytes()
        self.assertNotEqual(updated, old)
        self.assertEqual(active.read_bytes(), updated)
        self.call("codex-use", "login", "2", "--replace")
        self.assertEqual(active.read_bytes(), updated)

    def test_refresh_and_duplicate_protection(self):
        self.call("setup", "install", "codex")
        auth = self.codex / "auth.json"
        tokens = {"account_id": "shared", "access_token": "first"}
        auth.write_text(json.dumps({"tokens": tokens}))
        self.call("codex-use", "save", "work")
        tokens["access_token"] = "refreshed"
        auth.write_text(json.dumps({"tokens": tokens}, indent=4))
        self.assertEqual(self.call("codex-use", "current"), "work")
        self.call("codex-use", "remove", "work", "--yes", fail=True)
        self.call("codex-use", "save", "again", fail=True)
        self.call("codex-use", "save", "work", "--replace")
        shutil.copy(auth, self.codex / "accounts/legacy.json")
        rows = json.loads(self.call("codex-use", "list", "--json"))
        self.assertEqual(sum(row["active"] for row in rows), 1)
        for name in ("legacy", "work"):
            self.call("codex-use", "remove", name, "--yes", fail=True)
        auth.write_text("{")
        self.call("codex-use", "remove", "work", "--yes", fail=True)

    def test_shared_workspace_users(self):
        self.call("setup", "install", "codex")
        for name in ("one", "two"):
            payload = base64.urlsafe_b64encode(
                json.dumps({"sub": name}).encode()
            ).decode()
            (self.codex / "auth.json").write_text(
                json.dumps(
                    {
                        "tokens": {
                            "account_id": "workspace",
                            "id_token": f"x.{payload}.y",
                        }
                    }
                )
            )
            self.call("codex-use", "save", name)
            self.assertEqual(self.call("codex-use", "current"), name)

    def test_legacy_current_profile(self):
        self.call("setup", "install")
        for tool in ("agy", "codex"):
            cmd = tool + "-use"
            self.call(cmd, "login", "current", fail=True)
            self.call(cmd, "login", "old")
            self.call(cmd, "alias", "old", "current", fail=True)
            if tool == "agy":
                base = self.data / "profiles"
                (base / "old").rename(base / "current")
                (self.data / "active").write_text("current")
            else:
                self.call(cmd, "old")
                base = self.codex / "accounts"
                (base / "old.json").rename(base / "current.json")
            self.call(cmd, "rename", "current", "restored")
            self.assertEqual(self.call(cmd, "current"), "restored")

    def test_previous_profile(self):
        self.call("setup", "install")
        for tool in ("codex", "agy"):
            cmd = tool + "-use"
            self.call(cmd, "-", fail=True)
            self.call("setup", "add", tool, "2", "3")
            self.call(cmd, "2")
            self.call(cmd, "3")
            self.call(cmd, "3")
            self.call(cmd, "rename", "2", "other")
            self.call(cmd, "-")
            self.assertEqual(json.loads(self.call(cmd, "current", "--json")), "other")
            self.call(cmd, "-")
            self.assertEqual(self.call(cmd, "current"), "3")
            self.call(cmd, "remove", "other", "--yes")
            self.call(cmd, "-", fail=True)

    def test_private_filters(self):
        self.call("setup", "install")
        self.call("agy-use", "login", "2")
        self.call("agy-use", "alias", "2", "Office")
        for query in ("offi", "user+2@", "2"):
            output = self.call(
                "cli-accounts", "list", "--search", query, "--private", "--json"
            )
            self.assertNotIn("@", output)
            rows = json.loads(output)["agy"]
            self.assertEqual([e["name"] for e in rows], ["2"])
            self.assertIsNone(rows[0]["email"])
        self.assertNotIn("Office", self.call("agy-use", "list", "--active"))
        self.assertNotIn(
            "@", self.call("agy-use", "quota", "--private", QUOTA="hello@example.org")
        )
        self.assertNotIn("@", self.call("cli-accounts", "demo", "--private"))
        rows = json.loads(self.call("cli-accounts", "demo", "--active", "--json"))
        self.assertEqual([len(v) for v in rows.values()], [1, 1])
        self.call("cli-accounts", "--watch", "--json", fail=True)
        self.call("cli-accounts", "doctor", "--fix", "--active", fail=True)

    def test_doctor_repairs(self):
        self.call("setup", "install")
        self.call("codex-use", "login", "2")
        self.call("codex-use", "2")
        self.call("agy-use", "login", "2")
        files = [self.codex / "accounts/2.json", self.codex / "auth.json"]
        folders = [self.codex / "accounts", self.data / "profiles/2"]
        outside = self.home / "unrelated"
        outside.touch()
        outside.chmod(0o644)
        (self.codex / "accounts/link.json").symlink_to(outside)
        for path in files + folders:
            path.chmod(0o755)
        self.call("cli-accounts", "doctor", fail=True)
        self.call("cli-accounts", "doctor", "--fix")
        self.assertEqual(outside.stat().st_mode & 0o777, 0o644)
        for path in files + folders:
            self.assertEqual(
                path.stat().st_mode & 0o777, 0o600 if path in files else 0o700
            )

    def test_guided_missing_provider(self):
        (self.bin / "agy").unlink()
        output = self.call("setup", stdin="both\n\nwork\n")
        self.assertIn("Skipping agy", output)
        self.assertFalse((self.bin / "agy-use").exists())
        self.assertIn("work", self.call("codex-use", "list"))

    def test_completion_flags(self):
        self.call("setup", "install")
        for args, flag in [
            (("login", "work"), "--replace"),
            (("save", "work"), "--replace"),
            (("remove", "work"), "--yes"),
            (("doctor",), "--fix"),
        ]:
            self.assertIn(flag, self.call("codex-use", "completion", *args))
        self.assertNotIn(
            "--replace", self.call("agy-use", "completion", "login", "work")
        )
        for shell, cmd in (
            (
                "bash",
                'source ~/.local/share/cli-accounts/bash; COMP_WORDS=(cli-accounts update --); COMP_CWORD=2; _cli_accounts_complete; echo "${COMPREPLY[@]}"',
            ),
            (
                "zsh",
                'source ~/.local/share/cli-accounts/zsh; words=(cli-accounts update --); CURRENT=3; compadd() { print -l "$@"; }; _cli_accounts_complete',
            ),
        ):
            if shutil.which(shell):
                self.assertIn("--check", self.call(shell, "-fc", cmd))

    def test_bad_names(self):
        self.call("setup", "install")
        for command in ("agy-use", "codex-use"):
            for name in ("../escape", "list", "/tmp/escape"):
                self.call(command, "login", name, fail=True)

    def test_profile_edits(self):
        self.call("setup", "install")
        for tool in ("codex", "agy"):
            helper = tool + "-use"
            self.call("setup", "add", tool, "2", "3")
            self.call(helper, "2")
            self.call(helper, "alias", "2", "work")
            self.call(helper, "alias", "2", "3", fail=True)
            self.call(helper, "rename", "2", "office")
            self.call(helper, "rename", "work", "day")
            self.call(helper, "day")
            rows = json.loads(self.call(helper, "list", "--json"))
            active = next(r for r in rows if r["active"])
            self.assertEqual((active["name"], active["aliases"]), ("office", ["day"]))
            self.call(helper, "remove", "office", "--yes", fail=True)
            self.call(helper, "remove", "day", "--yes")
            self.assertIn("office", self.call(helper, "completion"))
            self.call(helper, "3")
            self.call(helper, "remove", "office", stdin="n\n")
            self.assertIn("office", self.call(helper, "completion"))
            self.call(helper, "remove", "office", stdin="y\n")
            self.assertNotIn("office", self.call(helper, "completion"))
            self.call(helper, "rename", "3", "../escape", fail=True)
        self.assertTrue(list((self.data / "removed").glob("office-*/home/mock-login")))
        self.call("agy-use", "remove", "1", "--yes", fail=True)

    def test_health_and_json(self):
        self.call("setup", "install")
        accounts = self.codex / "accounts"
        accounts.mkdir(mode=0o700)
        encoded = base64.urlsafe_b64encode(b'{"exp":1}').decode()
        path = accounts / "2.json"
        path.write_text(
            json.dumps({"tokens": {"access_token": f"secret.{encoded}.example"}})
        )
        path.chmod(0o600)
        (self.home / "mock-login").unlink()
        out = self.call("cli-accounts", "doctor", "--json", fail=True)
        self.assertNotIn("secret", out)
        info = json.loads(out)
        self.assertIn("expired", info["codex"][0]["error"])
        self.assertIn("login", info["agy"][0]["error"])
        out = json.loads(self.call("cli-accounts", "demo", "--json"))
        self.assertEqual(out["codex"][0]["limits"][0]["remaining_percent"], 83)
        self.assertIn("reset_seconds", out["agy"][0]["limits"][0])

    def test_completion_and_uninstall(self):
        self.call("setup", "install", "--shell", "bash")
        self.call("setup", "install", "--shell", "zsh")
        self.call("setup", "add", "codex", "2")
        self.call("setup", "add", "agy", "2")
        self.call("agy-use", "alias", "2", "work")
        self.assertIn(
            "work",
            self.call(
                "bash",
                "-c",
                'source ~/.bashrc; COMP_WORDS=(agy-use wo); COMP_CWORD=1; _cli_accounts_complete; echo "${COMPREPLY[@]}"',
            ),
        )
        if shutil.which("zsh"):
            self.assertIn(
                "work",
                self.call(
                    "zsh",
                    "-fc",
                    'source ~/.zshrc; words=(agy-use wo); CURRENT=2; compadd() { print -l "$@"; }; _cli_accounts_complete',
                ),
            )
        self.call("cli-accounts", "uninstall")
        for name in ("codex-use", "agy-use", "cli-accounts"):
            self.assertFalse((self.bin / name).exists())
        self.assertTrue((self.codex / "accounts/2.json").exists())
        self.assertTrue((self.data / "profiles/2/mock-login").exists())
        self.assertTrue((self.bin / "agy").exists())
        self.assertNotIn("cli-accounts", (self.home / ".zshrc").read_text())
        self.call("setup", "install")
        self.assertIn("work", self.call("agy-use", "completion"))

    def test_picker(self):
        self.call("setup", "install")
        self.call("setup", "add", "agy", "2")

        def pick(keys, program=("agy-use",), wait_for=b"cancel", refresh=False):
            master, slave = pty.openpty()
            try:
                with subprocess.Popen(
                    list(program),
                    stdin=slave,
                    stdout=slave,
                    stderr=slave,
                    env=self.env | {"QUOTA": "Gemini Models\tWeekly\t87%"},
                    cwd=self.home,
                ) as proc:
                    try:
                        screen = b""
                        while wait_for not in screen:
                            self.assertTrue(
                                select.select([master], [], [], 4)[0], screen
                            )
                            screen += os.read(master, 4096)
                        if "--private" in program:
                            self.assertNotIn(b"@", screen)
                        if refresh:
                            os.write(master, b"r")
                            screen = b""
                            while wait_for not in screen:
                                self.assertTrue(
                                    select.select([master], [], [], 4)[0], screen
                                )
                                screen += os.read(master, 4096)
                        os.write(master, keys)
                        self.assertEqual(proc.wait(timeout=5), 0)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
            finally:
                os.close(master)
                os.close(slave)

        pick(b"\x1b[B\r")
        self.assertEqual(self.call("agy"), "2")
        pick(b"\x1b[A\x1b")
        self.assertEqual(self.call("agy"), "2")

        self.call("agy-use", "alias", "1", "personal")
        pick(b"/pers\r", ("agy-use", "pick", "--private"), b"87%", True)
        self.assertEqual(self.call("agy-use", "current"), "1")
        pick(b"q", ("cli-accounts", "demo", "--watch", "--private"), b"83%", True)

    def test_quota_colors(self):
        self.call("setup", "install")
        screen = self.call(
            "script",
            "-qec",
            "cli-accounts demo",
            "/dev/null",
            TERM="xterm",
            COLUMNS="120",
        )
        for code in ("79", "221", "210"):
            self.assertIn("[38;5;" + code + "m", screen)
        self.assertIn("━", screen)
        simple = self.call(
            "script",
            "-qec",
            "cli-accounts demo",
            "/dev/null",
            NO_COLOR="1",
            COLUMNS="120",
        )
        self.assertNotIn("\x1b[", simple)

    def test_narrow_terminal(self):
        self.call("setup", "install")
        text = self.call(
            "script",
            "-qec",
            "cli-accounts demo --private",
            "/dev/null",
            NO_COLOR="1",
            COLUMNS="44",
        )
        self.assertLessEqual(max(map(len, text.splitlines())), 44)
        for value in ("83%", "65%", "34%", "48%", "12%", "92%", "47%"):
            self.assertIn(value, text)

    def test_update_local_release(self):
        # Redirect Git to a local disposable release. No external requests.
        self.call("setup", "install", "codex")
        self.call("setup", "add", "codex", "2")
        repo = self.home / "upstream"
        repo.mkdir()
        for folder in ("bin", "completions"):
            shutil.copytree(
                ROOT / folder,
                repo / folder,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        shutil.copy(ROOT / "setup", repo / "setup")
        core = repo / "bin/cli_accounts_core.py"
        import re

        core.write_text(
            re.sub(r'VERSION = "[0-9.]+"', 'VERSION = "99.0.0"', core.read_text())
        )

        def git(*args):
            self.call("git", "-C", str(repo), *args)

        git("init", "-q")
        git("add", ".")
        git(
            "-c",
            "user.name=Example",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "Test release",
        )
        git("tag", "v99.0.0")
        self.call(
            "git",
            "config",
            "--global",
            "url." + repo.as_uri() + ".insteadOf",
            "https://github.com/Kanishkchahar/cli-accounts.git",
        )
        before = self.call("cli-accounts", "--version")
        available = self.call(
            "cli-accounts", "update", "--check", GIT_ALLOW_PROTOCOL="file"
        )
        self.assertIn("99.0.0 available", available)
        self.assertEqual(self.call("cli-accounts", "--version"), before)
        self.call("cli-accounts", "update", GIT_ALLOW_PROTOCOL="file")
        self.assertEqual(self.call("cli-accounts", "--version"), "99.0.0")
        self.assertFalse((self.bin / "agy-use").exists())
        self.assertTrue((self.codex / "accounts/2.json").exists())
