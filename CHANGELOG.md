# Changelog

## 1.3.0 — 2026-11-26

Windows-oriented fork of `texliveonfly`:

- Added Windows support:
  - `tlmgr.bat` / `tlmgr.cmd` discovery.
  - UAC elevation through PowerShell and a temporary `.cmd` wrapper.
  - Elevated output log and exit-status file.
  - Windows ANSI code-page handling for temporary batch files.
  - cmd.exe-safe quoting and package-name validation.
- Added Windows argument parsing with `CommandLineToArgvW`.
- Merged compiler stderr into stdout and switched to `wait()`.
- Added decoding fallback for non-UTF-8 console output.
- Normalized CRLF and both path separators.
- Refactored POSIX privilege escalation to pass argv instead of shell strings.
- Added timeouts for the new-terminal privilege escalator.
- Fixed macOS detection (`sys.platform == "darwin"`).
- Fixed `.tfm` path handling and font-name recursion.
- Added unit tests and a complex XeLaTeX example.
- Updated documentation and help text.

## 1.2 — 2011-10-04

Original `texliveonfly` release by Saitulaa Naranong.

- Compiles a document, parses missing-package/font errors, calls
  `tlmgr search` and `tlmgr install`, and recompiles.
- Supports Linux and (as documented at the time) macOS.
