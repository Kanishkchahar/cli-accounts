# Changelog

## Unreleased

## 1.1.0

- Search the account picker with `/` and refresh quotas with `r`. Quota checks run in the background.
- Print the selected name with `current` or switch back with `-` in either helper.
- Watch quotas with `cli-accounts --watch`. Reports support `--active`, `--search` and `--private`.
- Detect Codex logins across formatting changes and token refreshes with stable account identifiers. Guard active profiles against removal and reject duplicate saves.
- Restrict permissions with `doctor --fix` and preview updates with `update --check`.
- Skip missing vendor CLIs during guided setup and complete more options in Bash and Zsh.
- Add an MIT license, automated release notes and Ruff checks.
- `codex-use NAME` and the Codex picker now restart the app server by default. Use `--no-restart` to skip it. Existing `--restart` commands still work.
- Removed `--switch-only` from both helpers. Switching never launches a chat. Antigravity still requires `--restart` to restart its server.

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
