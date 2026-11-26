# texlive-autoinstall

**Working title — pre-CTAN.** This is a Windows-oriented, Python 3 fork of
[`texliveonfly`](https://ctan.org/pkg/texliveonfly), the TeX Live
"download missing packages on the fly" helper originally written by
Saitulaa Naranong.

The original package has not been updated since 2011 and is documented as
Linux-only. This fork keeps the same basic workflow but adds and modernizes:

1. run the LaTeX compiler;
2. parse missing-file and missing-font errors;
3. find the owning TeX Live package with `tlmgr search --file`;
4. install it with `tlmgr install`;
5. recompile until the missing packages are gone.

> **Status:** experimental, pre-CTAN. The final CTAN name and whether this
> should be an upstream patch or a separate package are still being
> discussed. This repository is **not** the official `texliveonfly`
> distribution and is not affiliated with the original author.
>
> Upstream CTAN package: <https://ctan.org/pkg/texliveonfly>

## What changed

- **Windows support**
  - Locates `tlmgr.bat` / `tlmgr.cmd` instead of assuming `tlmgr.exe`.
  - Elevates through UAC with a temporary `.cmd` wrapper and PowerShell
    `Start-Process -Verb RunAs -Wait`.
  - Captures elevated output through a log file and a separate exit-status
    file, because UAC does not provide a usable pipe.
  - Handles `cmd.exe` quoting, `%` expansion and delayed expansion.
  - Uses the Windows ANSI code page for temporary `.cmd` files, so paths
    with Chinese user names are handled on Chinese Windows.
- **Argument handling**
  - Windows arguments are parsed with `CommandLineToArgvW`, so paths such as
    `C:\build` are not mangled by POSIX `shlex`.
  - POSIX systems continue to use `shlex.split`.
- **Process handling**
  - Compiler stdin is `DEVNULL` on Windows and for invalid/absent stdin.
  - stderr is merged into stdout to avoid pipe deadlocks and to capture all
    TeX errors.
  - Uses `wait()` instead of a busy poll loop.
  - Decodes UTF-8 first and falls back to the local Windows code page.
  - Normalizes CRLF and both `\` and `/` path separators.
- **Privilege handling**
  - POSIX level: `sudo`, macOS `osascript`, `gksudo`, `kdesudo`, or a new
    terminal. The new-terminal lock has a timeout.
  - Windows level: UAC, with `--terminal_only` to disable elevation.
- **Safety and robustness**
  - Validates package names before passing them to `tlmgr.bat`.
  - Rejects cmd.exe metacharacters in search terms.
  - Does not double-append `.tfm` to font paths.
  - Avoids infinite font-name recursion for names without lowercase letters.
  - Reports tlmgr failures without aborting a compile that might still have
    succeeded with warnings.
- **Documentation and tests**
  - Python 3.6+; shebang is `python3`.
  - Unit tests for helper functions.
  - A complex XeLaTeX example under `examples/`.

## Requirements

- Python 3.6 or later (tested with Python 3.15 on Windows).
- TeX Live 2010 or later.
- `tlmgr` must be available:
  - on `PATH`, or
  - passed with `--texlive_bin`.
- Windows 10/11, Linux, or macOS.
- Network access to a TeX Live repository when packages must be installed.

## Installation

Clone the repository and run the script directly:

```bash
git clone https://github.com/LUX-ETVERITAS/texlive-autoinstall.git
cd texlive-autoinstall
python3 texlive-autoinstall.py --help
```

On Windows, use `python` instead of `python3` if that is how Python is
installed.

There is no third-party Python dependency; the script uses only the
standard library.

## Usage

Basic:

```bash
python3 texlive-autoinstall.py document.tex
```

Choose a compiler:

```bash
python3 texlive-autoinstall.py -c xelatex document.tex
```

Specify the TeX Live bin directory:

```powershell
python texlive-autoinstall.py --texlive_bin "C:\texlive\2026\bin\windows" document.tex
```

Windows, system-wide TeX Live, UAC enabled (default):

```powershell
python texlive-autoinstall.py --texlive_bin "C:\texlive\2026\bin\windows" document.tex
```

Windows, per-user TeX Live or an already elevated terminal:

```powershell
python texlive-autoinstall.py --texlive_bin "C:\Users\name\texlive\2026\bin\windows" document.tex
```

Force tlmgr to run in the current terminal and do not request UAC:

```powershell
python texlive-autoinstall.py --terminal_only --texlive_bin "C:\texlive\2026\bin\windows" document.tex
```

Compile even if `tlmgr` cannot be found:

```bash
python3 texlive-autoinstall.py -f document.tex
```

Options:

| Option | Meaning |
| --- | --- |
| `-c`, `--compiler` | Compiler to run; default `pdflatex`. |
| `-a`, `--arguments` | Extra compiler arguments. |
| `--texlive_bin` | TeX Live `bin` directory containing `tlmgr` and the compiler. |
| `--terminal_only` | Do not use graphical sudo/UAC; run in this terminal. |
| `-s`, `--speech_when` | Speech notifications where supported (`espeak`/`say`). |
| `-f`, `--fail_silently` | Compile anyway if `tlmgr` is missing. |

## Windows notes

- TeX Live normally installs `tlmgr.bat`, not `tlmgr.exe`. The script
  searches for the batch wrappers explicitly.
- A system-wide TeX Live installation normally requires administrator
  rights. UAC is requested when the `tlpkg` directory is not writable.
- A per-user TeX Live installation usually needs no elevation.
- If `python` is not found in an SSH session, use the full path to
  `python.exe`; Windows OpenSSH sessions do not always inherit the user
  `PATH`.
- If the TeX Live `bin` directory is not on `PATH`, pass `--texlive_bin`.
- `--terminal_only` means "do not ask UAC"; it does not grant administrator
  rights.

## Tested configuration

The Windows path has been exercised with:

- Windows (OpenSSH session)
- Python 3.15.2 from Scoop
- TeX Live 2026 at `D:\texlive\2026\bin\windows`
- XeLaTeX 0.999998
- `examples/complex-example.tex`

The example intentionally uses packages that are often absent from a basic
TeX Live installation. The script installed, among others:

```text
mathtools, booktabs, multirow, makecell, pgfplots, tcolorbox,
pdfcol, tikzfill, siunitx, fontawesome5, listings, lastpage,
enumitem, caption, microtype, cleveref
```

It then produced a 5-page A4 PDF. See `docs/test-run-windows.md` for the
test summary.

## Known limitations

- Errors are recognized from the usual English LaTeX messages
  (`File ... not found`, `I can't find file`, and common font errors).
  Localized or heavily customized TeX messages may not be understood.
- The script installs packages one compile iteration at a time, as the
  original did.
- It does not run BibTeX/Biber or additional final passes. Run `latexmk`,
  or run the compiler again, to resolve cross-references and citations.
- System-wide TeX Live installations need administrator rights; UAC
  behavior depends on the local Windows policy.
- Automatic package installation is inherently a privileged operation:
  review the script and use it with the same trust you give any tool that
  invokes `tlmgr`.

## CTAN status

CTAN already contains `texliveonfly` (GPL-3.0, 2011, maintained by
Saitulaa Naranong). CTAN only accepts updates to an existing package from
its known author/maintainer.

This repository is therefore a **proposal**:

- either the changes can be sent upstream and the existing package updated;
- or, with CTAN's agreement, a separate package can be published under a
  new id such as `texlive-autoinstall`.

Please do not upload this repository to CTAN under the name
`texliveonfly`; that would conflict with the existing package.

## License

This work is distributed under the **GNU General Public License,
version 3 or later**.

- Original `texliveonfly.py`: Copyright (C) 2011 Saitulaa Naranong.
- Windows/Python 3 fork: Copyright (C) 2026 LUX-ETVERITAS and contributors.

See `LICENSE` for the full license text.

## Links

- CTAN `texliveonfly`: <https://ctan.org/pkg/texliveonfly>
- Original author: <https://ctan.org/author/naranong>
- CTAN upload help: <https://ctan.org/help/upload-pkg>
- TeX Live contribution guide: <https://tug.org/texlive/pkgcontrib.html>
