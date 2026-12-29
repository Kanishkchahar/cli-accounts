"""Shared local profile operations. No provider access during completion."""

import argparse
import base64
import fcntl
import json
import os
import re
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from cli_accounts_display import order

VERSION = "1.1.0"
COMMANDS = [
    "list",
    "current",
    "quota",
    "login",
    "save",
    "alias",
    "rename",
    "remove",
    "doctor",
    "help",
]
RESERVED = set(COMMANDS) | {"ls", "status", "run", "pick", "completion"}


def valid(name):
    return (
        isinstance(name, str)
        and (name not in RESERVED or name == "current")
        and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", name))
    )


def validate(name):
    if not valid(name):
        raise SystemExit("Use a non-reserved profile name, e.g. 2 or work.")
    return name


def new_name(name):
    # "current" was a valid profile before 1.1. Keep old names readable and renameable.
    if name == "current":
        raise SystemExit("The name current is reserved. Choose a different name.")
    return validate(name)


def write_name(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(validate(value) + "\n")
    os.replace(tmp.name, path)


def read_name(path, default=None):
    if path.is_symlink():
        raise SystemExit("Refusing a symbolic link in profile metadata.")
    try:
        return validate(path.read_text().strip())
    except FileNotFoundError:
        return default


def login_key(data):
    """Compare local snapshots only. Never display or persist these keys."""
    tokens = data.get("tokens")
    if isinstance(tokens, dict) and tokens:
        account = tokens.get("account_id")
        if isinstance(account, str) and account:
            # Workspaces can be shared by different users.
            subject = None
            try:
                payload = tokens["id_token"].split(".")[1]
                claims = json.loads(
                    base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
                )
                subject = claims.get("sub")
            except (ValueError, AttributeError, IndexError, KeyError, TypeError):
                pass
            return ("account", account, subject)
        return ("tokens", tokens)
    key = data.get("OPENAI_API_KEY")
    if isinstance(key, str) and key:
        return ("key", key)
    raise ValueError("Invalid login")


def file_key(path):
    if path.is_file() and not path.is_symlink():
        try:
            return login_key(json.loads(path.read_bytes()))
        except (ValueError, AttributeError):
            pass
    return None


def restrict(path, directory=False):
    """Only change an owned regular file or directory through its open descriptor."""
    if not path.exists() or path.is_symlink():
        return
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    if directory:
        flags |= os.O_DIRECTORY
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        expected = stat.S_ISDIR if directory else stat.S_ISREG
        if (
            info.st_uid == os.getuid()
            and expected(info.st_mode)
            and (directory or info.st_nlink == 1)
        ):
            os.fchmod(fd, 0o700 if directory else 0o600)
    finally:
        os.close(fd)


class Store:
    def __init__(self, provider, root):
        self.agy = provider == "agy"
        self.root = root
        self.accounts = root / ("profiles" if self.agy else "accounts")
        self.aliases = root / ("aliases" if self.agy else "account-aliases")
        self.previous = root / ("previous" if self.agy else ".codex-use-previous")
        self.current = root / ("active" if self.agy else "auth.json")

    def path(self, name):
        return self.accounts / (
            validate(name) if self.agy else validate(name) + ".json"
        )

    def names(self):
        names = {"1"} if self.agy else set()
        if self.accounts.is_dir() and not self.accounts.is_symlink():
            for path in self.accounts.iterdir():
                if path.is_symlink():
                    continue
                if self.agy and valid(path.name) and (path / ".signed-in").is_file():
                    names.add(path.name)
                if (
                    not self.agy
                    and path.suffix == ".json"
                    and valid(path.stem)
                    and path.is_file()
                ):
                    names.add(path.stem)
        return sorted(names, key=order)

    def links(self):
        if not self.aliases.is_dir() or self.aliases.is_symlink():
            return {}
        return {
            p.name: read_name(p)
            for p in self.aliases.iterdir()
            if valid(p.name) and p.is_file() and not p.is_symlink()
        }

    def resolve(self, name):
        target = self.links().get(validate(name), name)
        if target not in self.names():
            raise SystemExit(f"Unknown profile {name}. Use login to add it.")
        return target

    def matching(self, key):
        if key is None:
            return []
        return [name for name in self.names() if file_key(self.path(name)) == key]

    def active(self):
        if self.agy:
            return read_name(self.current, "1")
        matches = self.matching(file_key(self.current))
        if len(matches) > 1:
            # Prefer the exact snapshot for legacy duplicates.
            raw = self.current.read_bytes()
            for name in matches:
                if self.path(name).read_bytes() == raw:
                    return name
        return matches[0] if matches else None

    def switch_target(self, name):
        if name == "-":
            name = read_name(self.previous)
            if name is None:
                raise SystemExit("No previous profile.")
        return self.resolve(name)

    def remember(self, old, new):
        if old and old != new and old in self.names():
            write_name(self.previous, old)

    def repair(self):
        with self.lock():
            restrict(self.accounts, True)
            restrict(self.aliases, True)
            if not self.agy:
                restrict(self.current)
            for name in self.names():
                if not self.agy or name != "1":
                    restrict(self.path(name), self.agy)

    @contextmanager
    def lock(self):
        for p in (self.root, self.accounts, self.aliases):
            if p.is_symlink():
                raise SystemExit(f"Refusing symlink: {p}")
            p.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.root / ("lock" if self.agy else ".codex-use.lock")).open(
            "a"
        ) as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit("Another profile change is in progress.")
            yield

    def available(self, name):
        path = self.path(new_name(name))
        link = self.aliases / name
        if (self.agy and name == "1") or any(
            p.exists() or p.is_symlink() for p in (path, link)
        ):
            raise SystemExit(f"Profile or alias {name} already exists.")

    def alias(self, source, label):
        target = self.resolve(source)
        self.available(label)
        write_name(self.aliases / label, target)
        print(f"{label} now refers to profile {target}.")

    def rename(self, source, dest):
        target = self.resolve(source)
        self.available(dest)
        if source != target:
            (self.aliases / source).rename(self.aliases / dest)
        else:
            if self.agy and source == "1":
                raise SystemExit(
                    "Profile 1 is the default Antigravity login. Give it an alias instead."
                )
            links = self.links()
            current = self.active()
            previous = read_name(self.previous)
            self.path(source).rename(self.path(dest))
            if self.agy and current == source:
                write_name(self.current, dest)
            if previous == source:
                write_name(self.previous, dest)
            for label, original in links.items():
                if original == source:
                    write_name(self.aliases / label, dest)
        print(f"Renamed {source} to {dest}.")

    def remove(self, source, yes):
        target = self.resolve(source)
        alias = target != source
        if not alias:
            if self.agy and target == "1":
                raise SystemExit("The default Antigravity login cannot be removed.")
            if self.agy:
                protected = self.active() == target
            else:
                key = file_key(self.current)
                if self.current.is_symlink() or (self.current.exists() and key is None):
                    raise SystemExit(
                        "Cannot verify active login. Check auth.json first."
                    )
                protected = key is not None and key == file_key(self.path(target))
            if protected:
                raise SystemExit(
                    "Select another profile before removing the active one."
                )
        action = "Remove alias" if alias else "Remove saved login and aliases for"
        if not alias and self.agy:
            action = "Remove profile and aliases and archive its private home (including login and history) for"
        if not yes and input(f"{action} {source}? [y/N] ").strip().lower() not in (
            "y",
            "yes",
        ):
            print("Cancelled.")
            return
        if alias:
            (self.aliases / source).unlink()
        else:
            previous = read_name(self.previous)
            labels = [k for k, v in self.links().items() if v == source]
            path = self.path(source)
            if self.agy:
                archive = self.root / "removed"
                if archive.is_symlink():
                    raise SystemExit("Refusing symlink in archive path.")
                archive.mkdir(mode=0o700, exist_ok=True)
                dest = Path(tempfile.mkdtemp(dir=archive, prefix=source + "-")) / "home"
                path.rename(dest)
                print(f"Private archive (includes credentials): {dest}")
            else:
                path.unlink()
            if previous == source:
                self.previous.unlink(missing_ok=True)
            for label in labels:
                (self.aliases / label).unlink()
        print(f"Removed {source}.")

    def edit(self, cmd, args):
        if cmd == "alias" and len(args) == 2:
            self.alias(*args)
        elif cmd == "rename" and len(args) == 2:
            self.rename(*args)
        elif cmd == "remove" and args and args[1:] in ([], ["--yes"]):
            self.remove(args[0], len(args) > 1)
        else:
            raise SystemExit(
                "Usage: alias NAME LABEL, rename NAME NEW, remove NAME [--yes]"
            )

    def complete(self, args):
        profiles = self.names() + sorted(self.links())
        if not args:
            choices = (
                profiles + COMMANDS + ["-", "pick", "--private", "--help", "--version"]
            )
        elif args[0] in ("quota", "status", "list", "ls", "doctor", "current"):
            choices = ["--json", "--private"]
            if args[0] != "current":
                choices += ["--active", "--search"]
            if args[0] == "doctor":
                choices.append("--fix")
            if args[0] in ("quota", "status") and len(args) == 1:
                choices += profiles
        elif args[0] in profiles or args[0] == "-":
            choices = ["--restart"] if self.agy else ["--no-restart", "--restart"]
        elif args[0] in ("login", "save"):
            choices = [] if self.agy else ["--replace"]
            if args[0] == "login":
                choices.append("--no-browser" if self.agy else "--device-auth")
        elif args[0] == "remove" and len(args) == 2:
            choices = ["--yes"]
        elif len(args) == 1 and args[0] in ("alias", "remove", "rename"):
            choices = profiles
        elif args[0] == "pick":
            choices = ["--private"]
        else:
            choices = []
        print(*(x for x in choices if x not in args), sep="\n")


def report_parser(mode):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--private", action="store_true")
    if mode != "current":
        parser.add_argument("--active", action="store_true")
        parser.add_argument("--search")
    if mode == "doctor":
        parser.add_argument("--fix", action="store_true")
    return parser


def dispatch(store, args, reports, help_text):
    from cli_accounts_display import filtered, output, picker, record

    if args and args[0] in ("-h", "--help", "help"):
        print(help_text)
        return None
    if args == ["--version"]:
        print(VERSION)
        return None
    if args and args[0] == "completion":
        store.complete(args[1:])
        return None
    if not args and not (sys.stdin.isatty() and sys.stdout.isatty()):
        print(help_text)
        return None
    if args in ([], ["pick"], ["--private"], ["pick", "--private"]):
        active, links = store.active(), store.links()
        entries = [
            record(name, "", name == active, [k for k, v in links.items() if v == name])
            for name in store.names()
        ]
        choice = picker(entries, "agy" if store.agy else "codex", "--private" in args)
        return [choice] if choice else None
    cmd, *rest = args
    mode = {"ls": "list", "status": "quota"}.get(cmd, cmd)
    if mode not in ("list", "quota", "doctor", "current"):
        return args
    parser = report_parser(mode)
    if mode == "quota":
        parser.add_argument("name", nargs="?")
    opts = parser.parse_args(rest)
    if mode == "current":
        active = store.active()
        if opts.json:
            print(json.dumps(active))
        elif active:
            print(active)
        else:
            raise SystemExit("No active saved profile.")
        raise SystemExit(int(active is None))
    if mode == "doctor" and opts.fix:
        if opts.search is not None or opts.active:
            parser.error("--fix applies to all profiles and cannot be filtered")
        store.repair()
    names = (
        [store.resolve(opts.name)] if mode == "quota" and opts.name else store.names()
    )
    if opts.active:
        active = store.active()
        names = [name for name in names if name == active]
    entries = filtered(reports(mode, names), opts.search, opts.private)
    if not entries and not opts.json and (opts.active or opts.search is not None):
        print("No matching profiles.")
        raise SystemExit(0)
    raise SystemExit(output(entries, mode, opts.json))
