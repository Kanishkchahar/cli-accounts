# Changelog

## Unreleased

- Removed `--switch-only` from both helpers. Use `codex-use NAME` or `agy-use NAME` to switch without launching a chat. Add `--restart` to restart the server.

## 1.0.0

First versioned release of CLI Accounts for Linux.

- View both providers with `cli-accounts`, or try sample profiles with `cli-accounts demo`.
- Pick a profile with arrow keys, manage aliases, rename profiles and confirm removals.
- Inspect color-coded quota bars, reset countdowns and structured JSON reports.
- Check login status, local token expiry, permissions and shell configuration with `doctor`.
- Complete commands and profile names in Bash and Zsh.
- Update from release tags or uninstall without deleting saved profiles.

### Upgrading from an earlier checkout

Run `./setup install --replace` and reopen the terminal. Replaced helpers are backed up. Existing Codex snapshots and Antigravity homes remain in place. The Codex helper requires `--replace` to overwrite an existing named login. Its explicit `--restart` option uses the Codex daemon restart command.
