# Windows test run

This is the test that motivated the fork.

## Environment

- Windows host reached over OpenSSH
- Python 3.15.2 (Scoop)
- TeX Live 2026 at `D:\texlive\2026\bin\windows`
- XeTeX 0.999998
- Compiler: `xelatex`

The SSH session was running with an elevated administrator token, so
`tlmgr` could write to the system TeX Live installation without a UAC
prompt. On a normal desktop session, the script requests UAC instead.

## Command

```powershell
python C:\Users\lzuoss\texlive-autoinstall.py ^
  -c xelatex ^
  --texlive_bin "D:\texlive\2026\bin\windows" ^
  complex-example.tex
```

## Result

The example intentionally used several packages that were not present in
the installed TeX Live scheme. The script found and installed:

```text
mathtools, booktabs, multirow, makecell, pgfplots, tcolorbox,
pdfcol, tikzfill, siunitx, fontawesome5, listings, lastpage,
enumitem, caption, microtype, cleveref
```

After installation it recompiled successfully. Two additional XeLaTeX
passes resolved the table of contents, cross-references, and `LastPage`.
The final PDF is 5 pages, A4, 128,200 bytes.

The script exited with status 0. No fatal TeX errors remained.

## Notes

- The first compile stopped at the first missing `.sty`; the script then
  installed that package and repeated.
- `tlmgr update --self` ran once before the first install.
- The only non-fatal notice was PGFPlots recommending `compat=1.18`; the
  example uses `1.16`.
- The example source is `examples/complex-example.tex` in this repository.
