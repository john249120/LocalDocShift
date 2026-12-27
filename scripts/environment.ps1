# Dot-source this file first. Only process-scoped settings, no machine changes.
$ErrorActionPreference = "Stop"
$Project = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
if ([IO.Path]::GetPathRoot($Project) -ne "D:\") { throw 'Use a project on D:' }
$Cache = Join-Path $Project ".cache"
$WorkTemp = Join-Path $Project ".tmp"
foreach ($dir in @($Cache,$WorkTemp,"$Cache\profile","$Cache\appdata","$Cache\local")) {
    [IO.Directory]::CreateDirectory($dir) | Out-Null
}
$env:TEMP = $env:TMP = $env:TMPDIR = $WorkTemp
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
$env:PIP_CACHE_DIR = "$Cache\pip"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"
$env:PYINSTALLER_CONFIG_DIR = "$Cache\pyinstaller"
$env:APPDATA = "$Cache\appdata"
$env:LOCALAPPDATA = "$Cache\local"
$env:HOME = "$Cache\profile"
$env:USERPROFILE = "$Cache\profile"
$env:HOMEDRIVE = "D:"
$env:HOMEPATH = $env:HOME.Substring(2)
$env:XDG_CACHE_HOME = $Cache
$env:QT_QPA_PLATFORM = "offscreen"
$Python = Join-Path $Project ".venv\Scripts\python.exe"
function Invoke-LocalDocShiftPython {
    & $Python -B @args
    if ($LASTEXITCODE -ne 0) {throw "Python failed: $LASTEXITCODE"}
}
