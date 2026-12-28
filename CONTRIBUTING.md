# Contributing to CLI Accounts

Use a feature branch and a disposable home for experiments. Use fictional addresses under `example.org`. Never include login files, authorization links, real emails or account IDs in commits, screenshots or issue reports.

## Run the checks

```sh
python3 -m unittest discover -s tests -v
bash -n completions/bash
zsh -n completions/zsh
./bin/cli-accounts demo
```

The tests create private temporary homes, fake vendor binaries and a local Git release. They do not require API keys or vendor logins. Optional formatting checks use Ruff.

## Before opening a pull request

- Include the problem, a short reproduction and the expected behavior.
- Cover account operations with a test that also checks what must stay unchanged.
- Keep switching separate from starting or resuming a conversation.
- For quota changes, test absent fields, single windows and multiple windows. Avoid inferring a plan from an email address.
- For display changes, inspect a narrow terminal and a wide one, plus plain text and JSON. Use the demo for previews.
- Keep profile data and generated login artifacts outside the checkout.

If you find a potential security issue, avoid posting private data on a public issue. Use GitHub private vulnerability reporting if available, or contact the maintainer privately.
