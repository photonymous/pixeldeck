# Install Pixel Deck on Windows, for the current user (SPECIFICATION.md, 11.6).
#
#   irm https://github.com/photonymous/pixeldeck/releases/latest/download/install.ps1 | iex
#   or double-click install.cmd in a folder holding the release
#
# Run it again to update or repair. It finds a Python 3.10 or newer with
# tkinter; if there is none it offers to install one for this user with
# winget (no administrator needed), or says where to get it. Then it
# fetches the release, checks its checksum, and hands over to the Python
# installer inside it, which puts everything under your user folder.
#
# PIXELDECK_SOURCE   a folder or web address to fetch the release from
# PIXELDECK_PYTHON   the python.exe to use, instead of looking for one
# PIXELDECK_ANSWER   yes or no: the answer to every question
#
# Written for Windows PowerShell 5.1, in plain ASCII. Everything runs inside
# one script block, which ends with `return`, never `exit`: under `irm | iex`
# an exit would close the user's PowerShell window.

$PixelDeckHere = $PSScriptRoot
& {
    $Default = 'https://github.com/photonymous/pixeldeck/releases/latest/download'
    $Source = if ($env:PIXELDECK_SOURCE) { $env:PIXELDECK_SOURCE } else { $Default }

    function Ask([string]$Question) {
        if ($env:PIXELDECK_ANSWER -eq 'yes') { return $true }
        if ($env:PIXELDECK_ANSWER -eq 'no') { return $false }
        $answer = Read-Host "$Question [y/N]"
        return ($answer -match '^[yY]')
    }

    # The full path of a usable python.exe started as $Exe $Pre, or $null.
    function Get-Usable([string]$Exe, [string[]]$Pre) {
        if (-not $Exe) { return $null }
        if ($Exe -like '*\WindowsApps\*') { return $null }      # the Store's stand-in, or its Python
        try {
            $out = & $Exe @Pre -c "import sys, tkinter; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
        } catch {
            return $null
        }
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        $path = ([string]($out | Select-Object -Last 1)).Trim()
        # The Store's Python, even when reached through py -3: it redirects
        # writes under LOCALAPPDATA, so the install would not be where the
        # shortcut points. Judged by the path Python reports for itself.
        if ($path -like '*\WindowsApps\*') { return $null }
        if ($path -and (Test-Path -LiteralPath $path)) { return $path }
        return $null
    }

    function Find-Python {
        if ($env:PIXELDECK_PYTHON) { return Get-Usable $env:PIXELDECK_PYTHON @() }
        $py = Get-Command py -ErrorAction SilentlyContinue
        if ($py) { $found = Get-Usable $py.Source @('-3'); if ($found) { return $found } }
        foreach ($cmd in @(Get-Command python -All -ErrorAction SilentlyContinue)) {
            $found = Get-Usable $cmd.Source @(); if ($found) { return $found }
        }
        # Installed but not on this window's PATH (as just after winget): the usual folders.
        $folders = @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles", "${env:ProgramFiles(x86)}")
        foreach ($folder in $folders) {
            if (-not $folder -or -not (Test-Path -LiteralPath $folder)) { continue }
            $exes = Get-ChildItem -Path $folder -Filter 'Python3*' -Directory -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' }
            foreach ($exe in $exes) {
                if (Test-Path -LiteralPath $exe) { $found = Get-Usable $exe @(); if ($found) { return $found } }
            }
        }
        return $null
    }

    Write-Host 'Pixel Deck installer'

    # 1 and 2. A usable Python, or what to do for one.
    $Python = Find-Python
    if (-not $Python) {
        Write-Host ''
        Write-Host 'Pixel Deck requires Python 3.10 or newer with tkinter (tcl/tk).'
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        if ($winget) {
            # Shown exactly as it is run: the last two options accept the
            # package's license terms and winget's, which is said.
            $wingetArgs = @('install', '-e', '--id', 'Python.Python.3.14', '--scope', 'user',
                            '--accept-package-agreements', '--accept-source-agreements')
            Write-Host 'This command installs Python for your user account only, without administrator rights:'
            Write-Host ''
            Write-Host ('    winget ' + ($wingetArgs -join ' '))
            Write-Host ''
            Write-Host "Running this command accepts the Python license and the terms of the winget source."
            if (Ask 'Run this command now?') {
                & $winget.Source @wingetArgs
                $Python = Find-Python
            }
        }
        if (-not $Python) {
            Write-Host ''
            Write-Host 'Nothing was installed. Install Python from https://www.python.org/downloads/'
            Write-Host 'and leave "tcl/tk and IDLE" checked, as it is by default. If Python is already'
            Write-Host 'installed without that option, run the Python installer again, choose Modify,'
            Write-Host 'and check "tcl/tk and IDLE". Then run this installer again.'
            $global:LASTEXITCODE = 1
            return
        }
    }
    $version = & $Python -c "import sys; print(sys.version.split()[0])"
    Write-Host "Using $Python ($version)"

    # Optional: Pillow, into Pixel Deck's own folder, so this Python is left as it is.
    $extra = @()
    & $Python -c "import PIL" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host ''
        if (Ask 'Optional: install Pillow so that Pixel Deck can import JPEG files?') { $extra += '--with-pillow' }
    }

    # 3. The release: from beside this script if it is there, else fetched.
    #    Checked against SHA256SUMS and unpacked by Python.
    if (-not $env:PIXELDECK_SOURCE -and $PixelDeckHere -and
            (Test-Path -LiteralPath (Join-Path $PixelDeckHere 'pixeldeck.zip')) -and
            (Test-Path -LiteralPath (Join-Path $PixelDeckHere 'SHA256SUMS'))) {
        $Source = $PixelDeckHere
    }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('pixeldeck-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    try {
        $fetch = @'
import hashlib, io, os, re, sys, urllib.request, zipfile
src, tmp = sys.argv[1], sys.argv[2]
secure = src.lower().startswith("https://")
def fetch(name):
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", src):
        if not secure and src != os.environ.get("PIXELDECK_SOURCE"):
            raise ValueError(f"{src} is not an https:// address")
        req = urllib.request.Request(src.rstrip("/") + "/" + name, headers={"User-Agent": "pixeldeck-installer"})
        with urllib.request.urlopen(req, timeout=60) as r:
            if secure and not r.geturl().lower().startswith("https://"):
                raise ValueError("the server redirected to an address that is not https://")
            return r.read()
    with open(os.path.join(src, name), "rb") as fp:
        return fp.read()
try:
    data, sums = fetch("pixeldeck.zip"), fetch("SHA256SUMS").decode()
except Exception as e:
    sys.exit(f"Could not fetch the release ({e}). Nothing was installed.")
want = [l.split()[0] for l in sums.splitlines() if l.split()[1:] and l.split()[-1].lstrip("*") == "pixeldeck.zip"]
if not want or hashlib.sha256(data).hexdigest() != want[0].lower():
    sys.exit("The download is damaged: its checksum does not match. Nothing was installed.")
out = os.path.join(tmp, "release")
base = os.path.realpath(out)
with zipfile.ZipFile(io.BytesIO(data)) as z:
    for n in z.namelist():
        t = os.path.realpath(os.path.join(base, n))
        if n.startswith(("/", "\\")) or ".." in re.split(r"[/\\]", n) or os.path.commonpath([base, t]) != base:
            sys.exit("The download contains a file with an unsafe name. Nothing was installed.")
    z.extractall(out)
'@
        $fetchPy = Join-Path $tmp 'fetch.py'
        [IO.File]::WriteAllText($fetchPy, $fetch)
        Write-Host "Fetching Pixel Deck from $Source"
        & $Python -I $fetchPy $Source $tmp
        if ($LASTEXITCODE -ne 0) { return }

        # 4. The Python installer does the rest, and says what went where.
        Write-Host ''
        $release = Join-Path $tmp 'release'
        & $Python -I (Join-Path $release 'pixeldeck\installer.py') install --from $release --yes @extra
    } finally {
        Set-Location ([IO.Path]::GetTempPath())
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
# Started as a file (install.cmd), the exit code tells how it went; under
# `irm | iex` there is no file, and no exit, which would close the window.
if ($PixelDeckHere) { exit $LASTEXITCODE }
