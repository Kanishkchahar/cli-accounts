# CLI Accounts

Set up named accounts for Codex and Antigravity CLI on Linux. Use numbers like `1` and `2` or names like `personal` and `work`. The two CLIs have independent profiles.

## Switch accounts

Choose a profile once. The switch returns you to the terminal. Use the original CLI commands whenever you want to open or resume a chat.

| Action | Codex | Antigravity |
| --- | --- | --- |
| Select account 2 | `codex-use 2` | `agy-use 2` |
| Open a new chat | `codex` | `agy` |
| Choose a previous chat | `codex resume` | `agy agentview` |
| Continue the latest chat | `codex resume --last` | `agy --continue` |
| List accounts | `codex-use list` | `agy-use list` |
| Check quota | `codex-use quota` | `agy-use quota` |
| Check account 2 only | `codex-use quota 2` | `agy-use quota 2` |

Inside either CLI, type `/resume` to choose a previous chat. Each Antigravity profile has its own history. Codex profiles share local history.

## Read the quota display

Both tools show one line per profile. An asterisk marks the active profile. The email and quota columns use the same layout. For example, three accounts with different limits could look like this.

```text
* 1  sam@example.org (active)  5h left  36% (resets in 4h 3m) | Weekly left  90% (resets in 6d 23h)
  2  lee@example.org           Weekly left   0% (resets in 3d 7h)
  3  kai@example.org           Monthly left  75% (resets in 12d 4h)
```

The label comes from the window reported for that account. A single weekly or monthly allowance gets just one column. A reported 30-day window displays as Monthly. Other durations can appear as `3h` or `14d`. If a percentage is missing, the tool shows `?`. If no usable window is available, it shows `Quota unavailable`. The time until reset is shown separately from the full window duration.

Both commands print account emails in the terminal. Redact them before sharing screenshots. Codex reads the display email from the saved login locally. Antigravity uses `agy login --status`.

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

Run `agy-use 2` to select account 2, then `agy` to start Antigravity. A new profile may show a one-time theme or setup screen.

Run `agy-use 1` to return to the original login. Existing sessions keep their original profile. On Linux, `agy-use login 2` opens the sign-in link through your desktop's normal `xdg-open` so you can choose a Google account already signed in to your default browser. If a browser cannot open, use `agy-use login work --no-browser`. Each extra profile has its own home directory. Tools started by that CLI may also see different Git, SSH and shell settings.

## Example with Codex

With an existing Codex file login and no profiles saved yet, run the following.

```sh
./setup install codex
./bin/codex-use save 1
./setup add codex 2 3 4 5
```

If you are signed out, replace the save step with `./bin/codex-use login 1`. Run `codex-use 2` to select account 2, then `codex` to start Codex.

## Other options

- Use `--restart` to select the profile and restart its server without opening the interactive CLI. This can affect ongoing work and needs a compatible vendor CLI.
- For all options, run `agy-use help` or `codex-use help`.

## Installation and updates

- `./setup install` installs both helpers without starting a login. Add `--shell none` to print the PATH change instead of editing your shell startup file. Bash and Zsh are supported.
- `./setup add agy work personal` runs the repository helpers directly. If a login fails or you cancel, earlier successful logins stay saved. Resume with the remaining names.
- Existing helper scripts are kept by default. To update them, run `./setup install --replace`. The installer saves copies in `~/.local/share/cli-accounts-backups/`. This flag applies to scripts only.
- The installer copies scripts to `~/.local/bin` and puts a launcher for `agy` in `~/.local/share/agy-use/bin`. Keep the vendor executable in `~/.local/bin` or on PATH. The launcher leaves the vendor binary in place.
- To uninstall, remove the installed helper scripts, their shared `~/.local/bin/cli_accounts_display.py` module, the `agy` launcher symlink and the PATH line marked `# cli-accounts` from your shell startup file. Restore any previous helper scripts from your backup and make them executable again. Uninstalling leaves saved profiles on disk.

## Account data and limitations

Keep login files out of Git. Use the normal per-user locations and sign in separately on each machine. Anyone with access to those files may be able to use your accounts.

- **Codex** requires file-based authentication. It saves private snapshots under `$CODEX_HOME/accounts/`, defaulting to `~/.codex/accounts/`. The active marker compares file contents. After a token refresh, verify your identity and update that snapshot with `codex-use save work --replace`. To renew an expired login, use `codex-use login work --replace`. The quota command sends the selected ChatGPT credentials to the ChatGPT usage endpoint. That endpoint and the reported time windows can change.
- **Antigravity** profile `1` follows the vendor's default sign-in, which can be shared with other Antigravity apps. Additional profiles use file-based credentials, settings and history under `~/.local/share/agy-use/profiles/` with owner-only directory permissions. This relies on the `AGY_CLI_FORCE_FILE_TOKEN_STORAGE` setting observed in agy 1.6.4. Verify the selected account with `agy login --status` after upgrades. The list shows selected profiles even when a login expires. `agy-use save work` creates an alias, so signing out also signs out its original profile. Quotas come from `agy usage`.

## Tests

Run `python3 -m unittest discover -s tests -v`. The tests use temporary homes and simulated vendor commands. They make no live sign-ins.
