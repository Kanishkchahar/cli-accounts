<div align="center">

# CLI Accounts

**Switch Codex and Antigravity accounts. Keep your usual chat commands.**

[![Tests](https://github.com/Kanishkchahar/cli-accounts/actions/workflows/tests.yml/badge.svg)](https://github.com/Kanishkchahar/cli-accounts/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/Kanishkchahar/cli-accounts?color=4c9082&label=release)](https://github.com/Kanishkchahar/cli-accounts/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-4c9082)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-Bash%20%C2%B7%20Zsh-36465b)
![Python](https://img.shields.io/badge/Python-3.9%2B-39669b)

[Install](#install) · [Switch accounts](#switch-accounts) · [Check quotas](#check-quotas) · [Manage profiles](#manage-profiles) · [Troubleshooting](#troubleshooting)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard-dark.png">
  <img src="docs/dashboard-light.png" alt="CLI Accounts dashboard with two active profiles, color-coded remaining quota and reset countdowns for Codex and Antigravity" width="100%">
</picture>

<sub>Terminal screenshot of <code>cli-accounts demo</code> using fictional profiles. Run it locally without signing in.</sub>

</div>

## Install

On Linux, install Python 3.9+, Git and the [Codex](https://github.com/openai/codex) or [Antigravity](https://antigravity.google/docs/cli/) CLI you use. The helpers use the Python standard library. Run as your normal user.

```sh
git clone --depth 1 https://github.com/Kanishkchahar/cli-accounts.git && ./cli-accounts/setup install
```

This installs the default branch. For a tagged version, choose a [release](https://github.com/Kanishkchahar/cli-accounts/releases) and clone its tag with `--branch vX.Y.Z`. To upgrade from an existing checkout, run `./setup install --replace` after updating the source.

Open a new terminal for **Bash or Zsh completion**. Type `agy-use` or `codex-use` and press Tab to see commands and profile names.

<details>
<summary>Guided setup, single-provider installs and manual PATH configuration</summary>

From inside the checkout, choose one of these.

| Command | Result |
| --- | --- |
| `./setup` | Walk through installation and sign-ins, skipping missing vendor CLIs |
| `./setup install codex` | Install the dashboard and Codex helper |
| `./setup install agy` | Install the dashboard and Antigravity helper |
| `./setup install --replace` | Back up and replace existing helper scripts |
| `./setup install --shell none` | Keep shell startup files unchanged |

For manual shell setup put the launcher before the vendor executable.

```sh
export PATH="$HOME/.local/share/agy-use/bin:$HOME/.local/bin:$PATH"
```

For completion, source `~/.local/share/cli-accounts/bash` or `~/.local/share/cli-accounts/zsh` in the corresponding shell. The installer leaves the vendor executables in place.

</details>

## Switch accounts

### First-time setup

Suppose you already use a personal account and want to add a work account. Here, `1` means personal and `work` is a profile name you choose. You can use `2` instead of `work`. Codex and Antigravity keep separate lists, even when the names match.

| Command | What it does |
| --- | --- |
| `codex-use save 1` | Copies your current Codex login into profile `1` so you can switch back later. No sign-in is needed. Skip this if you already saved that login. |
| `codex-use login work` | Starts a new Codex sign-in. Choose your work account to save it as the Codex profile `work`. |
| `agy-use login work` | Opens Google sign-in for Antigravity. Choose your work Google account to save it as the Antigravity profile `work`. Your regular Antigravity login is already profile `1`. |

**Adding a profile leaves your current selection unchanged.** To use the new Codex account, run `codex-use work`, then `codex`. For Antigravity, run `agy-use work`, then `agy`. Switch back with `codex-use 1` or `agy-use 1`.

Already saved your work account as `2`? Use `codex-use alias 2 work` or `agy-use alias 2 work` to give it a shortcut without signing in again.

If you're signed out, start with `codex-use login 1` or `agy-use login 1`. Use `agy-use login work --no-browser` for manual sign-in or `codex-use login work --device-auth` for Codex device login.

### Everyday commands

| I want to… | Codex | Antigravity |
| --- | --- | --- |
| Show the selected name | `codex-use current` | `agy-use current` |
| Return to the previous account | `codex-use -` | `agy-use -` |
| Find profiles by name, alias or email | `codex-use list --search work` | `agy-use list --search work` |
| Pick an account | `codex-use` | `agy-use` |
| Switch directly | `codex-use work` | `agy-use work` |
| Open a chat | `codex` | `agy` |
| Find a previous chat | `codex resume` | `agy agentview` |
| Continue the latest chat | `codex resume --last` | `agy --continue` |
| List profiles | `codex-use list` | `agy-use list` |

The picker opens with local names and loads identities and remaining quota in the background. Use **↑ / ↓** or **j / k** to move, **/** to search, **r** to refresh and **Enter** to select. **Esc** clears a search or closes the picker. Use `codex-use pick --private` or `agy-use pick --private` when sharing your screen. Selecting a profile returns you to the prompt.

Each provider tracks its own previous selection. Repeating `-` toggles between the last two profiles. Selecting the same profile again preserves that history. `current` prints the canonical name, even when you selected an alias. It reads local state without checking whether a running server has reloaded it.

**Switching Codex profiles restarts the app server** so it picks up the selected login. This also applies to the picker and may interrupt ongoing work. Use `codex-use work --no-restart` to change only the login file. Antigravity restarts its server only with `agy-use work --restart`.

> [!NOTE]
> Codex profiles share local conversation history. Each additional Antigravity profile has a separate home, history and settings. Select the profile where you started an Antigravity chat to find it again.

## Check quotas

```sh
cli-accounts              # Both tools in one view
cli-accounts list         # Profiles without a quota check
cli-accounts --active     # Only the selected profiles
cli-accounts --private    # Hide email addresses
cli-accounts --watch      # Refresh every 60 seconds
cli-accounts --search work
codex-use quota           # Every saved Codex account
agy-use quota work        # One Antigravity account
```

In watch mode press **r** to refresh or **q** to quit. Try `cli-accounts demo --watch` with fictional data. Combine `--active`, `--private` and `--search TEXT` with quota, list or doctor reports. Search ignores case. Private mode hides email addresses in the terminal and JSON. Profile names and aliases stay visible.

<details>
<summary>Watch the dashboard switch to a private view</summary>

![Terminal demo showing all six fictional accounts, then only active profiles with email addresses hidden](docs/terminal-demo.gif)

</details>

The dot marks the selected account. Bars show **remaining** quota. Green means above 50%, amber means 20–50%, and red means below 20%. The time next to each percentage is the countdown to reset.

Only reported windows appear. A weekly-only profile gets one meter. A five-hour and weekly allowance gets two. A 30-day window appears as Monthly. A missing percentage displays as `?`. The tools never assume a free account has a particular allowance.

<details>
<summary>Colors, narrow terminals and scripting</summary>

Bars shrink or disappear in narrower terminals. Redirected output uses plain text. Choose a palette with `CLI_ACCOUNTS_THEME=light` or `CLI_ACCOUNTS_THEME=dark`. Use `NO_COLOR=1` to turn off color.

```sh
CLI_ACCOUNTS_THEME=light cli-accounts
NO_COLOR=1 agy-use quota
cli-accounts --json
codex-use quota work --json
agy-use list --json
cli-accounts doctor --json
```

List, quota and doctor return a JSON array per helper. `current --json` returns a profile name or `null` with a nonzero exit code when no saved profile matches. The combined command groups arrays by provider. Each record has a profile name, display identity, email when available, aliases, active state, limits, notes, health and error. Each limit includes a label, remaining percentage and seconds to reset. Missing numbers are `null`. Check the exit code for profile errors even when other rows succeed.

</details>

## Manage profiles

Replace `agy-use` with `codex-use` for the same operations. Names may be numbers or short labels.

```sh
agy-use alias 2 work      # Add a second name for profile 2
agy-use work              # Select profile 2
agy-use rename work team  # Rename the alias
agy-use remove team       # Remove only the alias
agy-use rename 2 studio   # Rename the profile itself
```

Codex detects duplicate saved logins. Use an alias for another name, or `codex-use save work --replace` to refresh the existing snapshot after checking the selected identity. Profiles named `current` from older versions can be renamed with `codex-use rename current my-profile` or the equivalent Antigravity command.

Before renaming or removing an Antigravity profile, close its sessions. Profile `1` is reserved for the default Antigravity login. Give it an alias instead of renaming it. To add several accounts, run `./setup add agy 2 3 4` or `./setup add codex 2 3 4` inside the checkout.

> [!WARNING]
> `remove` asks before changing anything. Switch away from an active profile first. Removing a Codex profile deletes its saved login file and aliases. Removing an Antigravity profile moves its private home, **including credentials and chat history**, into `~/.local/share/agy-use/removed/`. Local removal does not revoke provider access.

## Troubleshooting

Run **`cli-accounts doctor`** for both tools, or `codex-use doctor` and `agy-use doctor` separately. Codex checks saved files, permissions and token expiry locally. It cannot verify every token or API key. Antigravity uses its native login status and checks the launcher.

Run `cli-accounts doctor --fix` to restrict the permissions of owned Codex login files to `0600` and profile and alias directories to `0700`. This includes extra Antigravity profile homes. Repairs skip symlinks and hard-linked login files. They leave shell configuration, sign-ins and file contents alone. Use the provider-specific helper to limit the repair to one provider.

| Symptom | What to try |
| --- | --- |
| Antigravity opens the original account | Start a new shell. `command -v agy` should end in `.local/share/agy-use/bin/agy`. |
| Codex refreshed its login | The marker follows stable account and user IDs when available. Quota checks use the live login. To keep the refreshed credentials before switching away, check `codex login status` and run `codex-use save work --replace` for the matching profile. |
| A saved Codex login expired | Run `codex-use login work --replace`, then `codex-use work`. |
| A server keeps an older login | Finish ongoing work first. Run `codex-use work` again to retry the restart, or `agy-use work --restart` for Antigravity. |
| Live checks are slow | Query one profile with `quota NAME`. The combined view waits for both vendors. |

## Update or uninstall

```sh
cli-accounts --version
cli-accounts update --check   # Report newer tags without installing
cli-accounts update
cli-accounts uninstall
```

Update fetches the highest stable `vX.Y.Z` Git tag from this GitHub repository and runs its installer. Updates back up replaced scripts under `~/.local/share/cli-accounts-backups/`. Uninstall removes unchanged managed files and shell blocks. It preserves your profiles, archives, backups and vendor CLIs.

## Where your data lives

| Provider | Storage and access |
| --- | --- |
| Codex | File authentication under `$CODEX_HOME` (default `~/.codex`). Saved snapshots live in `accounts/`. Switching replaces `auth.json`. Quota requests use the ChatGPT usage endpoint. |
| Antigravity | Profile 1 follows the default vendor login. Other profiles use file credentials under `~/.local/share/agy-use/profiles/`. The launcher relies on `AGY_CLI_FORCE_FILE_TOKEN_STORAGE` observed in agy 1.6.4. Tools started inside these profiles may see different Git, SSH or shell settings. |

Keep these folders private. Terminal output and JSON can contain email addresses unless you pass `--private`. Use `cli-accounts demo` for screenshots. CLI Accounts is an independent project and vendor behavior may change.

[Release notes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Report a problem](https://github.com/Kanishkchahar/cli-accounts/issues)
