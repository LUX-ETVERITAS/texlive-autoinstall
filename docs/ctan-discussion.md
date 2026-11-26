# Draft message for the TeX Stack Exchange chat room

Room: <https://chat.stackexchange.com/rooms/41/tex-latex-and-friends>

This is a draft. Posting requires a Stack Exchange account and a logged-in
chat session; adjust the wording if needed.

---

Hi everyone,

I have been working on a Windows-support fork of
[`texliveonfly`](https://ctan.org/pkg/texliveonfly). The original script is
from 2011 and is documented as Linux-only; it does not handle `tlmgr.bat`,
UAC, `cmd.exe` quoting, or Windows code pages.

My version is a Python 3 rewrite that keeps the same workflow
(compile → find missing `.sty`/font → `tlmgr search --file` →
`tlmgr install` → recompile). I tested it on Windows with TeX Live 2026 and
XeLaTeX: it auto-installed 17 missing packages for a deliberately
package-heavy example and produced a 5-page PDF.

Repo: <https://github.com/LUX-ETVERITAS/texlive-autoinstall>

I would like to publish this properly, but I do not want to create a
duplicate CTAN package or step on the original maintainer. Would you
recommend:

1. contacting the original author/maintainer and submitting this as an
   upstream patch to `texliveonfly`;
2. asking CTAN for a separate package id (for example
   `texlive-autoinstall`);
3. or something else?

I am happy to upstream it if there is interest. Any packaging/community
advice would be appreciated.
