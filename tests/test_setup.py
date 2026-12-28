"""End-to-end checks using disposable homes and fake vendor CLIs."""

import base64
import json
import subprocess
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
            "PATH": f"{self.data}/bin:{self.bin}:/usr/bin:/bin",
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
        self.call("codex-use", "save", "work")
        self.assertEqual(
            (self.codex / "accounts/work.json").read_bytes(), active.read_bytes()
        )

    def test_bad_names(self):
        self.call("setup", "install")
        for command in ("agy-use", "codex-use"):
            for name in ("../escape", "list", "/tmp/escape"):
                self.call(command, "login", name, fail=True)
