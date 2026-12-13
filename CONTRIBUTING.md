# Contributing

Thanks for your interest! Issues and pull requests are welcome, in English or French.

## Reporting a problem

Open an issue with:

- what you did, what you expected and what happened;
- the output of `quietlinux status` (it contains no serial number);
- your keyboard layout, distribution and Plasma version;
- the relevant lines of `journalctl --user -u quietapps` (check them first: they contain window
  titles).

## Changes

1. Fork the repository and create a branch from `main`.
2. Keep changes focused; one topic per pull request.
3. Run the tests: `python3 -m unittest discover -s tests -v`.
4. Describe in the pull request what you changed and how you tested it on a keyboard.

Code style: Python 3.11+, standard library first, comments and identifiers in English. Anything
written to the keyboard must follow what [QuietLinux](https://github.com/xSTYX19x/QuietLinux)
documents and has captured; do not send untested commands to the keyboard.

By contributing you agree that your contribution is licensed under the GPL-3.0-or-later.
