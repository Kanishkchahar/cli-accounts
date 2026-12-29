# Contributing to CLI Accounts

Use a feature branch and a disposable home for experiments. Use fictional addresses under `example.org`. Never include login files, authorization links, real emails or account IDs in commits, screenshots or issue reports.

## Run the checks

```sh
ruff check .
ruff format --check .
python3 -m unittest discover -s tests -v
bash -n completions/bash
zsh -n completions/zsh
./bin/cli-accounts demo
```

The tests create private temporary homes, fake vendor binaries and a local Git release. They do not require API keys or vendor logins. CI runs Ruff for linting and formatting. The helpers themselves use only the Python standard library.

## Before opening a pull request

- Include the problem, a short reproduction and the expected behavior.
- Cover account operations with a test that also checks what must stay unchanged.
- Keep switching separate from starting or resuming a conversation.
- For quota changes, test absent fields, single windows and multiple windows. Avoid inferring a plan from an email address.
- For display changes, inspect a narrow terminal and a wide one, plus plain text and JSON. Use the demo for previews.
- Keep profile data and generated login artifacts outside the checkout.

If you find a potential security issue, avoid posting private data on a public issue. Use GitHub private vulnerability reporting if available, or contact the maintainer privately.

## Prepare a Linux release

1. Summarize user-facing changes under `## Unreleased` in `CHANGELOG.md`.
2. Run `python3 scripts/release.py vX.Y.Z` with the next stable version. It updates the Python version constant and moves the notes into a versioned section. If that section of unreleased notes is empty, it uses commit subjects since the previous release tag. Review these for clarity and private information.
3. Review `python3 scripts/release.py vX.Y.Z --notes`, run the checks and commit the version and changelog together.
4. When ready to publish, tag the reviewed commit and push the matching tag. GitHub Actions verifies the tag, version and changelog, then publishes a GitHub release after the Linux tests and lint checks pass. The release includes the changelog entry and generated GitHub notes.

The updater discovers stable Git tags directly, so a pushed version tag is visible even before the release job finishes.
