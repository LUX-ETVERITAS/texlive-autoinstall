import importlib.util
import os
import pathlib
import stat
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "texlive-autoinstall.py"

spec = importlib.util.spec_from_file_location("texlive_autoinstall", SCRIPT)
tlof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tlof)


class HelperTests(unittest.TestCase):
    def test_basename_any(self):
        self.assertEqual(tlof.basenameAny(r"C:\Users\name\a.sty"), "a.sty")
        self.assertEqual(tlof.basenameAny("/usr/share/texmf/a.sty"), "a.sty")
        self.assertEqual(tlof.basenameAny("a.sty"), "a.sty")
        self.assertEqual(tlof.basenameAny(""), "")

    def test_package_names(self):
        self.assertTrue(tlof.isValidPackage("collection-langchinese"))
        self.assertTrue(tlof.isValidPackage("12many"))
        self.assertTrue(tlof.isValidPackage("fontawesome5"))
        self.assertFalse(tlof.isValidPackage("foo & calc"))
        self.assertFalse(tlof.isValidPackage("foo|bar"))
        self.assertFalse(tlof.isValidPackage(""))
        self.assertFalse(tlof.isValidPackage(" foo"))

    def test_search_terms(self):
        self.assertTrue(tlof.isSafeSearchTerm("cmr10.tfm"))
        self.assertTrue(tlof.isSafeSearchTerm("foo bar.sty"))
        self.assertFalse(tlof.isSafeSearchTerm("foo&calc.sty"))
        self.assertFalse(tlof.isSafeSearchTerm("foo|calc.sty"))
        self.assertFalse(tlof.isSafeSearchTerm("foo%calc.sty"))
        self.assertFalse(tlof.isSafeSearchTerm(""))

    def test_batch_quoting(self):
        self.assertEqual(tlof.quoteForBatch("100%"), "100%%")
        self.assertEqual(
            tlof.quoteForBatch(r"C:\Program Files\TeX Live\tlmgr.bat"),
            r'"C:\Program Files\TeX Live\tlmgr.bat"')
        self.assertEqual(tlof.quoteForBatch("plain"), "plain")

    def test_temp_directory_name(self):
        self.assertTrue(
            tlof.defaultTempDirectory().endswith(".texlive-autoinstall"))

    def test_child_stdin_is_usable(self):
        self.assertIsNotNone(tlof.childStdin())

    @unittest.skipIf(tlof.IS_WINDOWS, "POSIX shlex test")
    def test_split_arguments_posix(self):
        result = tlof.splitArguments(
            '-interaction=nonstopmode -output-directory="my build"')
        self.assertEqual(
            result,
            ["-interaction=nonstopmode", "-output-directory=my build"])

    def test_find_executable_and_tlmgr(self):
        with tempfile.TemporaryDirectory() as tmp:
            if tlof.IS_WINDOWS:
                tool_name = "fake-tool.exe"
                tlmgr_name = "tlmgr.bat"
            else:
                tool_name = "fake-tool"
                tlmgr_name = "tlmgr"

            tool_path = os.path.join(tmp, tool_name)
            with open(tool_path, "w") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(
                tool_path,
                os.stat(tool_path).st_mode
                | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

            tlmgr_path = os.path.join(tmp, tlmgr_name)
            with open(tlmgr_path, "w") as f:
                f.write("@echo off\r\n" if tlof.IS_WINDOWS else "#!/bin/sh\n")
            os.chmod(
                tlmgr_path,
                os.stat(tlmgr_path).st_mode
                | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

            self.assertEqual(
                tlof.findExecutable("fake-tool", tmp),
                os.path.abspath(tool_path))
            self.assertEqual(
                tlof.findTlmgr(tmp),
                os.path.abspath(tlmgr_path))


if __name__ == "__main__":
    unittest.main()
