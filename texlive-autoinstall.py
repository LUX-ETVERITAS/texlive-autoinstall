#!/usr/bin/env python3

# default options; feel free to change!
defaultCompiler = "pdflatex"
defaultArguments = "-synctex=1 -interaction=nonstopmode"
defaultSpeechSetting = "never"

#
# texlive-autoinstall.py - "Downloading on the fly" (similar to MiKTeX)
#     for TeX Live.
#
# This is a Windows-oriented, Python 3 fork of texliveonfly.py by
# Saitulaa Naranong.  The original script was written on Ubuntu 10.04
# with TeX Live 2011 and documented as Linux-only.
#
# Given a .tex file, runs pdflatex (by default) repeatedly, using error
#     messages to install missing packages.
#
#
# Version 1.3.0 ; November 26, 2026
#
# Python 3.6+ recommended (Python 2.7 compatibility is best-effort).
# Works on Linux, macOS and Windows 10/11.
#
# Platform notes:
#   * Windows: TeX Live normally provides tlmgr.bat, not tlmgr.exe.
#     Do not rely on Popen(["tlmgr"]).
#   * Windows: a system-wide TeX Live needs UAC elevation; a per-user
#     installation usually does not.
#   * Windows: paths contain backslashes and the console may use a
#     legacy code page, so argument parsing and output decoding differ.
#   * macOS reports os.name == "posix"; detect it with
#     sys.platform == "darwin", not os.name == "mac".
#
# Copyright (C) 2011 Saitulaa Naranong
# Copyright (C) 2026 LUX-ETVERITAS and contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <http://www.gnu.org/copyleft/gpl.html>.

import re, subprocess, os, time, optparse, sys, shlex, shutil, locale, base64, io

try:
    from shutil import which
except ImportError:
    try:
        from distutils.spawn import find_executable as which
    except ImportError:
        which = None

try:
    DEVNULL = subprocess.DEVNULL
except AttributeError:
    DEVNULL = open(os.devnull, "wb")

try:
    shellQuote = shlex.quote
except AttributeError:
    from pipes import quote as shellQuote

scriptName = os.path.basename(__file__)     #the name of this script file
py3 = sys.version_info[0]  >= 3
text_type = type(u"")

IS_WINDOWS = (os.name == "nt")
# macOS also reports os.name == "posix"; use sys.platform.
IS_MACOS = (sys.platform == "darwin")

# global variables (necessary in py2; for py3 should use nonlocal)
installation_initialized = False
installing = False


#functions to support python3's usage of bytes in some places where 2 uses strings
def tobytesifpy3(s=None):
    if s is None or not py3:
        return s
    if isinstance(s, bytes):
        return s
    return s.encode("utf-8")


def frombytesifpy3(b=None):
    if b is None or not py3:
        return b
    if isinstance(b, str):
        return b
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        # TeX on Windows may emit the console code page (cp1252/cp936).
        return b.decode(locale.getpreferredencoding(False) or "utf-8",
                        errors="replace")


def communicateStr(process, s=None):
    """Popen.communicate() with strings regardless of the Python version."""
    (a, b) = process.communicate(tobytesifpy3(s))
    return (frombytesifpy3(a), frombytesifpy3(b))


def safeWrite(stream, text):
    """Write text even if the Windows console cannot encode every character."""
    if stream is None:
        return
    try:
        stream.write(text)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        data = text.encode(encoding, "replace")
        if py3:
            stream.write(data.decode(encoding, "replace"))
        else:
            stream.write(data)


def asText(s):
    """Return a text string on both Python 2 and Python 3."""
    if s is None:
        return u""
    if py3:
        return s
    if isinstance(s, text_type):
        return s
    return s.decode(locale.getpreferredencoding(False) or "mbcs", "replace")


def basenameAny(path):
    """basename() that accepts either Windows or POSIX separators."""
    if not path:
        return ""
    return path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


packageNamePattern = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")


def isValidPackage(name):
    """Reject names that could be interpreted by cmd.exe.

    The Windows tlmgr.bat wrapper is re-parsed by cmd.exe, so package
    names from compiler error messages must not contain shell
    metacharacters.
    """
    return bool(name and packageNamePattern.match(name))


def isSafeSearchTerm(term):
    """Reject cmd.exe metacharacters in file/font names used for searching."""
    return bool(term) and not re.search(r'[&|<>^%"!()\r\n]', term)


def defaultTempDirectory():
    # expanduser works with USERPROFILE on Windows and HOME on Unix.
    return os.path.join(os.path.expanduser("~"), ".texlive-autoinstall")


def ensureDirectory(path):
    try:
        os.makedirs(path)
    except OSError:
        if not os.path.isdir(path):
            raise


def childStdin():
    """Return a valid stdin handle for a child process.

    WINDOWS: pythonw/TeXworks may not provide a usable stdin handle, so
    use DEVNULL instead.  On POSIX keep the terminal's stdin for
    interactive compiler modes when it is actually valid.
    """
    if IS_WINDOWS or sys.stdin is None:
        return DEVNULL
    try:
        sys.stdin.fileno()
    except (AttributeError, ValueError, OSError):
        return DEVNULL
    return sys.stdin


def findExecutable(name, binDir=""):
    """Find an executable, with Windows extension handling.

    WINDOWS: explicit .bat/.cmd names are tried because an extensionless
    Popen(["tlmgr"]) is not guaranteed to find tlmgr.bat.
    """
    if not name:
        return None

    name = os.path.expanduser(name)
    if binDir:
        binDir = os.path.expanduser(binDir)

    if os.path.dirname(name):
        candidates = [name]
    elif binDir:
        candidates = [os.path.join(binDir, name)]
    else:
        candidates = [name]

    extensions = [""]
    if IS_WINDOWS and not os.path.splitext(name)[1]:
        extensions += [".exe", ".bat", ".cmd"]

    for candidate in candidates:
        for ext in extensions:
            path = candidate + ext
            if os.path.dirname(path):
                if os.path.isfile(path):
                    if IS_WINDOWS or os.access(path, os.X_OK):
                        return os.path.abspath(path)
            else:
                found = which(path) if which else None
                if found:
                    return found
    return None


def findTlmgr(binDir=""):
    """Locate tlmgr.

    WINDOWS: TeX Live normally ships tlmgr.bat, not tlmgr.exe.  Try the
    batch names before the extensionless name.
    """
    names = ["tlmgr.bat", "tlmgr.cmd", "tlmgr.exe", "tlmgr"] \
        if IS_WINDOWS else ["tlmgr"]
    for name in names:
        path = findExecutable(name, binDir)
        if path:
            return path
    return None


def splitArguments(arguments):
    """Split a command-line argument string.

    POSIX: use shlex.
    WINDOWS: use CommandLineToArgvW so that C:\\path is not mangled by
    POSIX backslash escaping.
    """
    if not arguments:
        return []
    if not IS_WINDOWS:
        return shlex.split(arguments)

    import ctypes

    argc = ctypes.c_int()
    shell32 = ctypes.windll.shell32
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    shell32.CommandLineToArgvW.argtypes = [
        ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]

    argv = shell32.CommandLineToArgvW(
        asText(arguments), ctypes.byref(argc))
    if not argv:
        return []

    try:
        return [argv[i] for i in range(argc.value)]
    finally:
        kernel32 = ctypes.windll.kernel32
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(argv)


def tlmgrArgv(tlmgr, args):
    # Keep arguments as a list.  On Windows tlmgr is normally tlmgr.bat;
    # Popen can start it directly, and no shell string is built here.
    return [tlmgr] + list(args)


def quoteForBatch(arg):
    """Quote one argument for a temporary .cmd file."""
    arg = arg.replace("%", "%%")
    if not arg or any(ch in arg for ch in ' \t"&|<>^()'):
        return '"' + arg.replace('"', '""') + '"'
    return arg


def generateWindowsSudoer(thisTerminalOnly, tempDirectory):
    """UAC-based elevation for Windows.

    A temporary .cmd wrapper is used because Start-Process -Verb RunAs
    cannot reliably redirect output through a pipe.  The wrapper writes
    tlmgr output to a log file; the parent reads the log afterwards.
    """
    def ensureTempDir():
        try:
            os.makedirs(tempDirectory)
        except OSError:
            if not os.path.isdir(tempDirectory):
                raise

    def elevate(argv, description=""):
        if thisTerminalOnly:
            # Windows has no universal sudo command.  Run here and let
            # tlmgr report the "not writable" error if the tree is locked.
            process = subprocess.Popen(argv, stdin=DEVNULL)
            process.wait()
            if process.returncode != 0:
                raise OSError(
                    "tlmgr exited with code {0}; rerun without "
                    "--terminal_only to use UAC".format(process.returncode))
            return

        ensureTempDir()
        cmdPath = os.path.join(tempDirectory, "texlive-autoinstall-elevated.cmd")
        logPath = os.path.join(tempDirectory, "texlive-autoinstall-elevated.log")
        statusPath = os.path.join(tempDirectory, "texlive-autoinstall-elevated.status")

        # Remove stale output before launching the elevated process.
        for path in (logPath, statusPath):
            try:
                os.remove(path)
            except OSError:
                pass

        commandLine = " ".join(quoteForBatch(a) for a in argv)
        logArg = quoteForBatch(logPath)
        statusArg = quoteForBatch(statusPath)
        try:
            # Write with the ANSI code page: cmd.exe does not read UTF-8
            # .cmd files reliably.  This matters for Chinese user names.
            with io.open(cmdPath, "w", encoding="mbcs", newline="\r\n") as f:
                f.write(u"@echo off\n")
                f.write(u"setlocal DisableDelayedExpansion\n")
                f.write(u"{0} > {1} 2>&1\n".format(
                    asText(commandLine), asText(logArg)))
                f.write(u"set TLOF_RC=%ERRORLEVEL%\n")
                f.write(u"echo %TLOF_RC% > {0}\n".format(
                    asText(statusArg)))
                f.write(u"exit /b %TLOF_RC%\n")
        except (UnicodeEncodeError, LookupError):
            raise OSError(
                "Cannot write the temporary .cmd file under {0}; the path "
                "contains characters unsupported by the system code page. "
                "Install TeX Live under an ASCII path or run tlmgr "
                "manually.".format(tempDirectory))

        print("{0}: Requesting administrator privileges through UAC...".format(
            scriptName))

        # -EncodedCommand avoids quoting the PowerShell script itself.
        # Start cmd.exe explicitly: Start-Process handles .exe files more
        # reliably than .cmd files when -Verb RunAs is used.
        ps = ("$p = Start-Process -FilePath $env:ComSpec -ArgumentList "
              "'/d','/c','\"\"{0}\"\"' -Verb RunAs -Wait -PassThru; "
              "exit $p.ExitCode").format(
                  asText(cmdPath).replace("'", "''"))
        encoded = base64.b64encode(ps.encode("utf-16-le"))
        if py3:
            encoded = encoded.decode("ascii")

        powershell = findExecutable("powershell.exe") or "powershell"
        process = subprocess.Popen(
            [powershell, "-NoProfile", "-NonInteractive",
             "-EncodedCommand", encoded],
            stdin=DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        (out, err) = communicateStr(process)

        logExists = os.path.exists(logPath)
        logText = ""
        if logExists:
            with io.open(logPath, "rb") as f:
                logText = frombytesifpy3(f.read())
            if logText:
                safeWrite(sys.stdout, logText)
                if not logText.endswith("\n"):
                    safeWrite(sys.stdout, "\n")
                sys.stdout.flush()

        status = None
        if os.path.exists(statusPath):
            try:
                with io.open(statusPath, "r", encoding="ascii") as f:
                    status = int(f.read().strip())
            except (OSError, ValueError):
                status = None

        failureCode = status if status not in (None, 0) else process.returncode
        if process.returncode != 0 or (status not in (None, 0)):
            # No log and no status means UAC itself failed/was canceled.
            # If tlmgr ran, keep the output for debugging and let the
            # caller compile again: tlmgr may have installed the package
            # while returning a warning (e.g. one bogus extra name).
            if logExists or status is not None:
                print("{0}: Elevated tlmgr exited with code {1}; "
                      "see {2}.  Continuing.".format(
                          scriptName, failureCode, logPath))
                return
            raise OSError("UAC elevation failed or was canceled: {0}".format(
                (err or "").strip()))

        if not logExists and status is None:
            raise OSError("UAC elevation produced no output; the elevated "
                          "command may not have started.")

        # Success: remove the temporary wrapper, log and exit status.
        for path in (cmdPath, logPath, statusPath):
            try:
                os.remove(path)
            except OSError:
                pass

    return elevate


def generateSudoer(this_terminal_only=False, tempDirectory=None):
    """Return a function elevate(argv, description) that runs argv as admin.

    POSIX: sudo, osascript on macOS, gksudo/kdesudo, or a new
    terminal window.
    Windows: UAC through PowerShell; there is no universal sudo command.
    """
    if tempDirectory is None:
        tempDirectory = defaultTempDirectory()

    if IS_WINDOWS:
        return generateWindowsSudoer(this_terminal_only, tempDirectory)

    lockfilePath = os.path.join(tempDirectory, "newterminal_lock")
    #NOTE: double-escaping \\ is neccessary for a slash to appear in the bash command
    # in particular, double quotations in the command need to be written \\"
    def spawnInNewTerminal(argv):
        ensureDirectory(tempDirectory)

        #creates lock file
        lockfile = open(lockfilePath, 'w')
        lockfile.write("Terminal privilege escalator running.")
        lockfile.close()

        #builds the command and the line that removes the lock
        commandString = " ".join(shellQuote(a) for a in argv)
        bashCommand = '''echo \\"A new terminal is being used for privilege escalation.\\n{0}\\n\\";{1}; rm {2}'''.format(
            "-" * 18, commandString, shellQuote(lockfilePath))

        #runs the bash command in a new terminal
        terminalProcess = None
        try:
            terminalProcess = subprocess.Popen(
                ['x-terminal-emulator', '-e',
                 'sh -c "{0}"'.format(bashCommand)])
        except OSError:
            try:
                terminalProcess = subprocess.Popen(
                    ['xterm', '-e', 'sh -c "{0}"'.format(bashCommand)])
            except OSError:
                try:
                    os.remove(lockfilePath)
                except OSError:
                    pass
                raise

        #doesn't let us proceed until the lock file has been removed by the bash command
        deadline = time.time() + 300
        while os.path.exists(lockfilePath):
            if terminalProcess is not None:
                poll = terminalProcess.poll()
                if poll not in (None, 0):
                    try:
                        os.remove(lockfilePath)
                    except OSError:
                        pass
                    raise OSError(
                        "terminal privilege escalator exited with code {0}".format(
                            poll))
            if time.time() > deadline:
                try:
                    os.remove(lockfilePath)
                except OSError:
                    pass
                raise OSError("timed out waiting for the privilege escalator")
            time.sleep(0.1)

    def runSudoCommand(argv):
        if this_terminal_only:
            process = subprocess.Popen(["sudo"] + argv)
            process.wait()
            if process.returncode != 0:
                # Do not raise: tlmgr may have installed the package but
                # returned a warning.  The next compile will show whether
                # the package is actually present.
                print("{0}: sudo exited with code {1}; continuing.".format(
                    scriptName, process.returncode))
        elif IS_MACOS:
            command = " ".join(shellQuote(a) for a in argv)
            process = subprocess.Popen(['osascript'], stdin=subprocess.PIPE)
            communicateStr(
                process,
                '''do shell script "{0}" with administrator privileges'''.format(
                    command.replace("\\", "\\\\").replace('"', '\\"')))
            if process.returncode != 0:
                print("{0}: osascript exited with code {1}; continuing.".format(
                    scriptName, process.returncode))
        else:
            lastError = None
            # Keep the original gksudo/kdesudo order.  Do not add pkexec:
            # on headless/SSH systems it can block waiting for a polkit
            # agent, whereas the new-terminal sudo fallback always works.
            for elevator in ("gksudo", "kdesudo"):
                try:
                    process = subprocess.Popen([elevator] + argv)
                except OSError as e:
                    lastError = e
                    continue
                process.wait()
                if process.returncode != 0:
                    print("{0}: {1} exited with code {2}; continuing.".format(
                        scriptName, elevator, process.returncode))
                return
            if lastError:
                raise lastError
            raise OSError("no graphical sudo program found")

    # First tries one-liner graphical/terminal sudo, then opens extended command in new terminal
    # raises OSError if both do
    def attemptSudo(argv, description=""):
        try:
            runSudoCommand(argv)
        except OSError:
            if this_terminal_only:
                print("The sudo command has failed and we can't launch any more terminals.")
                raise
            else:
                print("Default graphical privilege escalator has failed for some reason.")
                if description:
                    print("{0}: {1}".format(scriptName, description))
                print("A new terminal will open and you may be prompted for your sudo password.")
                spawnInNewTerminal(["sudo"] + argv)

    return attemptSudo


#speech_setting = "never" prioritized over all others: "always", "install", "fail"
def generateSpeakers(speech_setting):
    speech_setting = speech_setting.lower()
    doNothing = lambda x, failure = None : None

    #most general inputs, always speaks
    generalSpeaker = lambda expression,  failure = False : speakerFunc(expression)

    if "never" in speech_setting:
        return (doNothing, doNothing)

    try:
        if IS_MACOS:
            speaker = subprocess.Popen(['say'], stdin=subprocess.PIPE )
        else:
            # Linux and Windows: use espeak when available, otherwise be silent.
            speaker = subprocess.Popen(['espeak'], stdin=subprocess.PIPE )
    except:
        return (doNothing, doNothing)

    def speakerFunc(expression):
        if not expression.endswith("\n"):
            expression += "\n"
        try:
            speaker.stdin.write(tobytesifpy3(expression))
            speaker.stdin.flush()
        except: #very tolerant of errors here
            print("An error has occurred when using the speech synthesizer.")

    #if this is called, we're definitely installing.
    def installationSpeaker(expression):
        global installing
        installing = True   #permanantly sets installing (for the endSpeaker)
        if "install" in speech_setting:
            speakerFunc(expression)

    def endSpeaker(expression,  failure = False):
        if installing and "install" in speech_setting or failure and "fail" in speech_setting:
            speakerFunc(expression)

    if "always" in speech_setting:
        return (generalSpeaker, generalSpeaker)
    else:
        return (installationSpeaker, endSpeaker)

#generates speaker for installing packages and an exit function
def generateSpeakerFuncs(speech_setting):
    (installspeaker,  exitspeaker) = generateSpeakers(speech_setting)

    def exiter(code = 0):
        exitspeaker("Compilation{0}successful.".format(", un" if code != 0 else " "),  failure = code != 0 )
        sys.exit(code)

    return (installspeaker, exiter)


def generateTLMGRFuncs(tlmgr, speaker, sudoFunc):
    #checks that tlmgr is installed, raises OSError otherwise
    #also checks whether we need to escalate permissions, using fake remove command
    process = subprocess.Popen(
        tlmgrArgv(tlmgr, ["remove"]),
        stdin=DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE)
    (tlmgr_out, tlmgr_err) = communicateStr(process)

    #tlmgr prints the same "You don't have permission ... not writable"
    #message on Unix and Windows, so this probe is cross-platform.
    combined = (tlmgr_out + "\n" + tlmgr_err).lower()
    permission_denied = any(
        marker in combined for marker in (
            "don't have permission",
            "not writable",
            "permission denied",
            "access is denied"))
    # The permission text is emitted by tlmgr's check_on_writable() and is
    # not localized, so the message is more reliable than the exit code:
    # "tlmgr remove" can also fail for unrelated backup warnings.
    default_permission = not permission_denied

    def runTlmgr(args, capture=False):
        argv = tlmgrArgv(tlmgr, args)
        if capture:
            process = subprocess.Popen(
                argv, stdin=DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            (out, err) = communicateStr(process)
            return (out, err, process.returncode)
        process = subprocess.Popen(argv, stdin=DEVNULL)
        process.wait()
        return ("", "", process.returncode)

    #always call on first update; updates tlmgr and checks permissions
    def initializeInstallation():
        updateInfo = "Updating tlmgr prior to installing packages\n(this is necessary to avoid complaints from itself)."
        print( scriptName + ": " + updateInfo)

        if default_permission:
            (_out, _err, returnCode) = runTlmgr(["update", "--self"])
            if returnCode != 0:
                print("{0}: tlmgr update --self exited with code {1}".format(
                    scriptName, returnCode))
        else:
            print( "\n{0}: Default user doesn't have permission to modify the TeX Live distribution; upgrading to administrator privileges for installation mode.\n".format(scriptName) )
            sudoFunc(tlmgrArgv(tlmgr, ["update", "--self"]), updateInfo)

    def installPackages(packages):
        global installation_initialized
        if not packages:
            return

        validPackages = []
        skippedPackages = []
        for package in packages:
            if isValidPackage(package):
                if package not in validPackages:
                    validPackages.append(package)
            else:
                skippedPackages.append(package)

        if skippedPackages:
            print("{0}: Ignoring suspicious package name(s): {1}".format(
                scriptName, " ".join(skippedPackages)))
        if not validPackages:
            return

        if not installation_initialized:
            initializeInstallation()
            installation_initialized = True

        packagesString = " ".join(validPackages)
        print("{0}: Attempting to install LaTex package(s): {1}".format( scriptName, packagesString ) )

        if default_permission:
            (_out, _err, returnCode) = runTlmgr(["install"] + validPackages)
            if returnCode != 0:
                print("{0}: tlmgr install exited with code {1}".format(
                    scriptName, returnCode))
        else:
            sudoFunc(
                tlmgrArgv(tlmgr, ["install"] + validPackages),
                "Attempting to install LaTeX package(s): " + packagesString)

    #strictmatch requires an entire /file match in the search results
    def getSearchResults(preamble, term, strictMatch):
        fontOrFile =  "font" if "font" in preamble else "file"
        term = term.replace("\\", "/")
        if not term:
            return []
        if not isSafeSearchTerm(term):
            print("{0}: Refusing suspicious {1} name: {2}".format(
                scriptName, fontOrFile, term))
            return []
        speaker("Searching for missing {0}: {1} ".format(fontOrFile, term))
        print( "{0}: Searching repositories for missing {1} {2}".format(scriptName, fontOrFile,  term) )

        process = subprocess.Popen(
            tlmgrArgv(tlmgr, ["search", "--global", "--file", term]),
            stdin=DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        ( output ,  stderrdata ) = communicateStr(process)
        output = output.replace("\r\n", "\n").replace("\r", "\n")
        outList = output.split("\n")

        if process.returncode != 0 and not output.strip():
            print("{0}: tlmgr search failed: {1}".format(
                scriptName, stderrdata.strip()))

        results = ["latex"]    #latex 'result' for removal later

        for line in outList:
            #tlmgr reports repository paths with "/" even on Windows;
            #TeX log paths may use "\".  Normalize both.
            line = line.strip().replace("\\", "/")
            if line.startswith(preamble) and (not strictMatch or line.endswith("/" + term)):
                #filters out the package in:
                #   texmf-dist/.../package/file
                #and adds it to packages
                parts = [p for p in line.split("/") if p]
                if len(parts) >= 2:
                    results.append(parts[-2].strip())
                if len(parts) >= 3:
                    results.append(parts[-3].strip()) #occasionally the package is one more slash before

        results = sorted(set(results) - set(["latex", ""]))    #removes duplicates

        if len(results) == 0:
            speaker("File not found.")
            print("{0}: No results found for {1}".format( scriptName, term ) )
        else:
            speaker("Installing.")

        return results

    def searchFilePackage(file):
        #tlmgr indexes file names, not document-relative paths.
        return getSearchResults("texmf-dist/", basenameAny(file).strip(), True)

    def searchFontPackage(font):
        font = re.sub(r"\((.*)\)", "", font)    #gets rid of parentheses
        font = basenameAny(font).strip()
        if not font:
            return []
        results = getSearchResults("texmf-dist/fonts/", font , False)

        #allow for possibility of lowercase
        if len(results) == 0:
            lowerFont = font.lower()
            return [] if lowerFont == font else searchFontPackage(lowerFont)
        else:
            return results

    def searchAndInstall(searcher,  entry):
        installPackages(searcher(entry))
        return entry    #returns the entry just installed

    return ( lambda entry : searchAndInstall(searchFilePackage,  entry),  lambda entry : searchAndInstall(searchFontPackage,  entry) )

def generateCompiler(compiler, arguments, texDoc, exiter):
    def readFromProcess(process):
        chunks = []
        while True:
            line = process.stdout.readline()
            if not line:
                break
            line = frombytesifpy3(line)
            chunks.append(line)
            safeWrite(sys.stdout, line)
        sys.stdout.flush()
        return ("".join(chunks), process.wait())

    def compileTexDoc():
        try:
            # Merge stderr into stdout so error messages are captured and
            # the pipe cannot deadlock (important on Windows).
            process = subprocess.Popen(
                [compiler] + splitArguments(arguments) + [texDoc],
                stdin=childStdin(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT)
        except OSError:
            print( "{0}: Unable to start {1}; are you sure it is installed?\n\n"
                   "(Or run {2} --help for info on how to choose a different compiler.)".format(
                       scriptName, compiler, scriptName))
            exiter(1)
        return readFromProcess(process)

    return compileTexDoc

### MAIN PROGRAM ###

if __name__ == '__main__':
    # pythonw/TeXworks may have no stdout/stderr at all.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if py3:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(errors="replace")

    # Parse command line
    parser = optparse.OptionParser(
        usage="\n\n\t%prog [options] file.tex\n\nUse option --help for more info.",
        description = 'This program downloads TeX Live packages "on the fly" while compiling .tex documents.  ' +
            'Some of its default options can be directly changed in {0}.  For example, the default compiler can be edited on line 4.'.format(scriptName) ,
        version='1.3.0',
        epilog = 'Copyright (C) 2011 Saitulaa Naranong.  This program comes with ABSOLUTELY NO WARRANTY; see the GNU General Public License v3 for more info.' ,
        conflict_handler='resolve'
    )

    parser.add_option('-h', '--help', action='help', help='print this help text and exit')
    parser.add_option('-c', '--compiler', dest='compiler', metavar='COMPILER',
        help='your LaTeX compiler; defaults to {0}'.format(defaultCompiler), default=defaultCompiler)
    parser.add_option('-a', '--arguments', dest='arguments', metavar='ARGS',
        help='arguments to pass to compiler; default is: "{0}"'.format(defaultArguments) , default=defaultArguments)
    parser.add_option('--texlive_bin', dest='texlive_bin', metavar='LOCATION',
        help='Custom location for the TeX Live bin folder '
             '(Windows example: C:\\texlive\\2024\\bin\\windows)', default="")
    parser.add_option('--terminal_only', action = "store_true" , dest='terminal_only', default=False,
        help="Force tlmgr to run in this terminal.  On Windows this disables UAC elevation; "
             "on Unix it disables graphical sudo and new terminal windows.")
    parser.add_option('-s',  '--speech_when' , dest='speech_setting', metavar="OPTION",  default=defaultSpeechSetting ,
        help='Toggles speech-synthesized notifications (Linux espeak / macOS say; ignored if no engine is available).  '
             'OPTION can be "always", "never", "installing", "failed", or some combination.')
    parser.add_option('-f', '--fail_silently', action = "store_true" , dest='fail_silently',
        help="If tlmgr cannot be found, compile document anyway.", default=False)

    (options, args) = parser.parse_args()

    if len(args) == 0:
        parser.error( "{0}: You must specify a .tex file to compile.".format(scriptName) )

    texDoc = args[0]

    compiler_path = findExecutable(options.compiler, options.texlive_bin) \
        or options.compiler

    (installSpeaker, exitScript) = generateSpeakerFuncs(options.speech_setting)
    compileTex = generateCompiler( compiler_path, options.arguments, texDoc, exitScript)

    #initializes tlmgr, responds if the program not found
    tlmgr_path = findTlmgr(options.texlive_bin)
    try:
        if not tlmgr_path:
            raise OSError("tlmgr not found")
        (installFile,  installFont) = generateTLMGRFuncs(
            tlmgr_path, installSpeaker,
            generateSudoer(options.terminal_only))
    except OSError:
        if options.fail_silently:
            (output, returnCode)  = compileTex()
            exitScript(returnCode)
        else:
            parser.error(
                "{0}: It appears tlmgr is not installed or is not on PATH.  {1}\n"
                "On Windows, try --texlive_bin C:\\texlive\\2024\\bin\\windows".format(
                    scriptName,
                    "Are you sure you have TeX Live 2010 or later?"
                    if not options.texlive_bin else "Check the --texlive_bin path."))

    #loop constraints
    done = False
    previousFile = ""
    previousFontFile = ""
    previousFont =""

    #keeps running until all missing font/file errors are gone, or the same ones persist in all categories
    while not done:
        (output, returnCode)  = compileTex()
        output = output.replace("\r\n", "\n").replace("\r", "\n")

        #most reliable: searches for missing file
        filesSearch = re.findall(r"! LaTeX Error: File `([^`']*)' not found" , output) + re.findall(r"! I can't find file `([^`']*)'\." , output)
        filesSearch = [ name for name in filesSearch
                        if os.path.normcase(basenameAny(name))
                        != os.path.normcase(basenameAny(texDoc)) ]  #strips our .tex doc from list of files
        #next most reliable: infers filename from font error
        fontsFileSearch = [
            name if name.lower().endswith(".tfm") else name + ".tfm"
            for name in re.findall(r"! Font \\[^=]*=([^\s]*)\s", output) ]
        #brute force search for font name in files
        fontsSearch =  re.findall(r"! Font [^\n]*file[:\\/]([^:\\/\n]*)[:\\/]", output) + re.findall(r"! Font \\[^/\\]*[/\\]([^/\\]*)[/\\]", output)

        try:
            if len(filesSearch) > 0 and filesSearch[0] != previousFile:
                previousFile = installFile(filesSearch[0] )
            elif len(fontsFileSearch) > 0 and fontsFileSearch[0] != previousFontFile:
                previousFontFile = installFile(fontsFileSearch[0])
            elif len(fontsSearch) > 0 and fontsSearch[0] != previousFont:
                previousFont = installFont(fontsSearch[0])
            else:
                done = True
        except OSError as e:
            print("\n{0}: Unable to update; all privilege escalation attempts have failed!".format(scriptName) )
            if str(e):
                print(str(e))
            print("We've already compiled the .tex document, so there's nothing else to do.\n  Exiting..")
            exitScript(returnCode)

    exitScript(returnCode)
