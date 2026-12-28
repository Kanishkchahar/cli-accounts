"""Shared local profile operations. No provider access during completion."""

import fcntl
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from cli_accounts_display import order

VERSION = "1.0.0"
COMMANDS = [
    "list",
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
        and name not in RESERVED
        and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", name))
    )


def validate(name):
    if not valid(name):
        raise SystemExit("Use a non-reserved profile name, e.g. 2 or work.")
    return name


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


class Store:
    def __init__(self, provider, root):
        self.agy = provider == "agy"
        self.root = root
        self.accounts = root / ("profiles" if self.agy else "accounts")
        self.aliases = root / ("aliases" if self.agy else "account-aliases")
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

    def active(self):
        if self.agy:
            return read_name(self.current, "1")
        if not self.current.is_file() or self.current.is_symlink():
            return None
        raw = self.current.read_bytes()
        for name in self.names():
            if self.path(name).read_bytes() == raw:
                return name
        return None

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
        path = self.path(name)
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
            self.path(source).rename(self.path(dest))
            if self.agy and current == source:
                write_name(self.current, dest)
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
            if self.active() == target or (
                not self.agy
                and self.current.is_file()
                and not self.current.is_symlink()
                and self.current.read_bytes() == self.path(target).read_bytes()
            ):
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
        choices = self.names() + sorted(self.links())
        if not args:
            choices += COMMANDS
        elif args[0] in ("quota", "status", "list", "ls", "doctor"):
            choices = (
                choices if len(args) == 1 and args[0] in ("quota", "status") else []
            ) + ["--json"]
        elif args[0] in choices:
            choices = ["--restart"] if self.agy else ["--no-restart", "--restart"]
        elif args[0] == "login":
            choices = ["--no-browser"] if self.agy else ["--device-auth"]
        elif len(args) != 1 or args[0] not in ("alias", "remove", "rename"):
            choices = []
        print(*choices, sep="\n")


def dispatch(store, args, reports, help_text):
    from cli_accounts_display import output, picker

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
    if not args or args == ["pick"]:
        choice = picker(reports("list", store.names()), "agy" if store.agy else "codex")
        return [choice] if choice else None
    cmd, *rest = args
    mode = {"ls": "list", "status": "quota"}.get(cmd, cmd)
    if mode not in ("list", "quota", "doctor"):
        return args
    as_json = "--json" in rest
    if as_json:
        rest.remove("--json")
    if rest and (len(rest) != 1 or mode != "quota"):
        raise SystemExit(help_text)
    names = [store.resolve(rest[0])] if rest else store.names()
    entries = reports(mode, names)
    raise SystemExit(output(entries, mode, as_json))
