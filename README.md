# CLI Accounts

Set up named accounts for Codex and Antigravity CLI on Linux. Use numbers like `1` and `2` or names like `personal` and `work`. The two CLIs have independent profiles.

## Guided setup

Use Python 3.9 or newer and install the vendor CLIs you want to use first. Run the following in this checkout as your normal user.

```sh
./setup
```

Choose `agy`, `codex`, or `both`. The wizard installs the helpers, lists saved profiles and asks for any new names. Enter names separated by spaces. Complete each sign-in with the vendor, choosing the intended account each time. Press Enter to skip a prompt. Open a new terminal after installation.

**Already have a login?** Antigravity profile `1` uses the original login. If you are signed out, include `1` when adding accounts. For Codex, save your current file login before switching because selecting another profile replaces the active `auth.json`. Skip saving if it is already listed as active.

## Example with five Antigravity accounts

With your original account already signed in, add four more in sequence.

```sh
./setup install agy
./setup add agy 2 3 4 5
```

In a new terminal, try the following.

```sh
agy-use list
agy-use 2
agy login --status
agy-use quota
agy
```

If `agy` still opens profile 1 after a switch, use `agy-use run` to start the selected profile directly. Terminals opened before installation may still find the vendor binary first. Open a new terminal or run the following in the current one.

```sh
export PATH="$HOME/.local/share/agy-use/bin:$PATH"
command -v agy
agy login --status
```

The path should end in `.local/share/agy-use/bin/agy`. A newly added profile may show a one-time theme or setup screen on its first launch.

Both `agy-use list` and `agy-use quota` show the email reported by `agy login --status` for each profile. Quota output keeps the email and all usage details on one line per profile. Email addresses are read live and appear in terminal output. The helper does not cache them.

Run `agy-use 1` to return to the original login. Existing sessions keep their original profile. On Linux, `agy-use login 2` opens the sign-in link through your desktop's normal `xdg-open` so you can choose a Google account already signed in to your default browser. If a browser cannot open, use `agy-use login work --no-browser`. Each extra profile has its own home directory. Tools started by that CLI may also see different Git, SSH and shell settings.

## Example with Codex

With an existing Codex file login and no profiles saved yet, run the following.

```sh
./setup install codex
./bin/codex-use save 1
./setup add codex 2 3 4 5
```

If you are signed out, replace the save step with `./bin/codex-use login 1`. In a new terminal, run `codex-use 2`, then `codex login status`. Open a new Codex session after switching.

| Action | Codex | Antigravity |
| --- | --- | --- |
| Show profiles | `codex-use list` | `agy-use list` |
| Add a login | `codex-use login work` | `agy-use login work` |
| Select a profile | `codex-use work` | `agy-use work` |
| Show all quotas | `codex-use quota` | `agy-use quota` |
| Show one quota | `codex-use quota work` | `agy-use quota work` |
| Select and restart the CLI server | `codex-use work --restart` | `agy-use work --restart` |

`--restart` calls the vendor's server command and can affect ongoing work. Older CLI versions may lack that command. Selection happens before the restart.

## Installation and updates

- `./setup install` installs both helpers without starting a login. Add `--shell none` to print the PATH change instead of editing your shell startup file. Bash and Zsh are supported.
- `./setup add agy work personal` runs the repository helpers directly. If a login fails or you cancel, earlier successful logins stay saved. Resume with the remaining names.
- Existing helper scripts are kept by default. To update them, run `./setup install --replace`. The installer saves copies in `~/.local/share/cli-accounts-backups/`. This flag applies to scripts only.
- The installer copies scripts to `~/.local/bin` and puts a launcher for `agy` in `~/.local/share/agy-use/bin`. Keep the vendor executable in `~/.local/bin` or on PATH. The launcher leaves the vendor binary in place.
- To uninstall, remove the installed helper scripts, the `agy` launcher symlink and the PATH line marked `# cli-accounts` from your shell startup file. Restore any previous helper scripts from your backup and make them executable again. Uninstalling leaves saved profiles on disk.

## Account data and limitations

Keep login files out of Git. Use the normal per-user locations and sign in separately on each machine. Anyone with access to those files may be able to use your accounts.

- **Codex** requires file-based authentication. It saves private snapshots under `$CODEX_HOME/accounts/`, defaulting to `~/.codex/accounts/`. The active marker compares file contents. After a token refresh, verify your identity and update that snapshot with `codex-use save work --replace`. To renew an expired login, use `codex-use login work --replace`. The quota command sends the selected ChatGPT credentials to the ChatGPT usage endpoint. That endpoint and the reported time windows can change.
- **Antigravity** profile `1` follows the vendor's default sign-in, which can be shared with other Antigravity apps. Additional profiles use file-based credentials, settings and history under `~/.local/share/agy-use/profiles/` with owner-only directory permissions. This relies on the `AGY_CLI_FORCE_FILE_TOKEN_STORAGE` setting observed in agy 1.6.4. Verify the selected account with `agy login --status` after upgrades. The list shows selected profiles even when a login expires. `agy-use save work` creates an alias, so signing out also signs out its original profile. Quotas come from `agy usage`.

## Tests

Run `python3 -m unittest discover -s tests -v`. The tests use temporary homes and simulated vendor commands. They make no live sign-ins.
