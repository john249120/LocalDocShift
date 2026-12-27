[CmdletBinding()]
param(
    [string] $ReviewKit,
    [string] $VisualStudioRoot,
    [string] $BasePython = "D:\DeepSeek\tools\python-3.14\python\python.exe",
    [string] $LibreOffice = "D:\DeepSeek\tools\office-tools\libreoffice",
    [string] $FFmpeg = "D:\DeepSeek\tools\ffmpeg-9.1\bin",
    [string] $UnlockMusic = "D:\DeepSeek\tools\unlock-music-cli\um.exe",
    [ValidatePattern('^[0-9A-Fa-f]{40}$')]
    [string] $SigningThumbprint,
    [ValidateSet('CurrentUser','LocalMachine')][string] $SigningStore='CurrentUser',
    [string] $SignToolPath,
    [string] $TimestampUrl,
    [switch] $RequireSigned,
    [switch] $SkipInstall,
    [switch] $Test,
    [switch] $Deploy
)

. "$PSScriptRoot\authenticode.ps1"
if (($RequireSigned -or $SignToolPath -or $TimestampUrl) -and -not $SigningThumbprint) {
    throw "A signing thumbprint is required"
}
. "$PSScriptRoot\environment.ps1"
Push-Location -LiteralPath $Project
try {
    if (-not (Test-Path -LiteralPath "$LibreOffice\program\soffice.com" -PathType Leaf)) {
        throw "Missing portable office engine at $LibreOffice"
    }
    $sourceKit = Join-Path (Split-Path -Parent ([IO.Path]::GetFullPath($FFmpeg).TrimEnd('\'))) 'FFmpeg-9.1-source.zip'
    if (-not (Test-Path -LiteralPath $sourceKit -PathType Leaf)) { throw "缺少 FFmpeg 对应源码包：$sourceKit" }
    foreach ($binary in @("ffmpeg.exe","ffprobe.exe")) {
        if (-not (Test-Path -LiteralPath (Join-Path $FFmpeg $binary) -PathType Leaf)) {
            throw "Missing audio engine binary at $(Join-Path $FFmpeg $binary)"
        }
    }
    if (-not (Test-Path -LiteralPath $UnlockMusic -PathType Leaf)) {
        throw "Missing Unlock Music CLI at $UnlockMusic"
    }
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        & $BasePython -B -I -m venv --without-pip "$Project\.venv"
        if ($LASTEXITCODE) { throw 'Cannot create venv' }
        Invoke-LocalDocShiftPython -m ensurepip --default-pip
    }
    if (-not $SkipInstall) {
        Invoke-LocalDocShiftPython -m pip install --no-compile --only-binary=:all: -r requirements.txt -c requirements.lock
    }
    Invoke-LocalDocShiftPython -m pip check
    if ($Test) {
        $env:LDS_MATRIX='1'
        Invoke-LocalDocShiftPython -m unittest discover -s tests -v
    }
    Invoke-LocalDocShiftPython scripts\make-icon.py
    $dist = Join-Path $Project "dist"
    $package = Join-Path $dist "LocalDocShift"
    if (Test-Path -LiteralPath $package) {
        if ((Resolve-Path -LiteralPath $package).Path -ne $package -or
            ((Get-Item -LiteralPath $package -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            -not (Test-Path -LiteralPath "$package\release.json") -or
            (Get-Content -LiteralPath "$package\release.json" -Raw | ConvertFrom-Json).app -ne "LocalDocShift") {
            throw 'Existing build directory not recognized. Aborting without overwriting.'
        }
        $archive=Join-Path $WorkTemp ("dist-" + [guid]::NewGuid().ToString('N'))
        Move-Item -LiteralPath $package -Destination $archive
        Write-Host "Prior package preserved at $archive"
    }
    $options=@(
        '-m','PyInstaller','--onedir','--windowed','--noupx','--name','LocalDocShift',
        '--distpath',$dist,'--specpath',"$Project\build\spec",'--workpath',"$Project\build\work",
        '--icon',"$WorkTemp\logo.ico",'--paths',$Project,
        '--collect-data','docx','--copy-metadata','pdf2docx','--copy-metadata','pymupdf',
        '--hidden-import','fitz','--hidden-import','pymupdf',
        '--hidden-import','localdocshift.audio_engine.qqmusic_decrypt',
        '--exclude-module','pymupdf.layout','--exclude-module','pymupdf4llm',
        '--exclude-module','onnxruntime','--exclude-module','tkinter','--exclude-module','PySide6.QtWebEngineCore',
        "$Project\app.py"
    )
    Invoke-LocalDocShiftPython @options
    foreach ($rel in @("engine\libreoffice","engine\ffmpeg\bin","engine\audio","engine\unlock-music","output","data","data\logs","data\lo-profile","data\tmp","data\cache")) {
        [IO.Directory]::CreateDirectory((Join-Path $package $rel)) | Out-Null
    }
    & "$env:SystemRoot\System32\robocopy.exe" $LibreOffice "$package\engine\libreoffice" /E /XJ /R:1 /W:1 /MT:8 /NFL /NDL /NJH /NP /XD lo-profile __pycache__ tests test /XF LibreOffice_*.msi *.pyc '.~lock.*#'
    if ($LASTEXITCODE -ge 8) { throw 'Portable LibreOffice copy failed' }
    foreach ($binary in @("ffmpeg.exe","ffprobe.exe")) {
        Copy-Item -LiteralPath (Join-Path $FFmpeg $binary) -Destination "$package\engine\ffmpeg\bin\$binary" -Force
    }
    Copy-Item -LiteralPath $sourceKit -Destination "$package\engine\ffmpeg\FFmpeg-9.1-source.zip"
    foreach ($item in @(
        @("$Project\localdocshift\audio_engine\LICENSE","engine\audio\mflac2mp3-LICENSE.txt"),
        @("$Project\localdocshift\audio_engine\NOTICE","engine\audio\mflac2mp3-NOTICE.txt"),
        @("$Project\licenses\ffmpeg\FFmpeg-LICENSE.txt","engine\ffmpeg\FFmpeg-LICENSE.txt")
    )) {
        Copy-Item -LiteralPath $item[0] -Destination (Join-Path $package $item[1]) -Force
    }
    [IO.Directory]::CreateDirectory((Join-Path $package "engine\audio\source")) | Out-Null
    Copy-Item -LiteralPath "$Project\localdocshift\audio_engine\qqmusic_decrypt.py" -Destination "$package\engine\audio\source\qqmusic_decrypt.py" -Force
    Copy-Item -LiteralPath $UnlockMusic -Destination "$package\engine\unlock-music\um.exe" -Force
    Copy-Item -LiteralPath "$Project\licenses\unlock-music\LICENSE" -Destination "$package\engine\unlock-music\LICENSE" -Force
    Copy-Item -LiteralPath "$Project\docs\便携版.md" -Destination "$package\README.md"
    foreach ($name in @("LICENSE","THIRD_PARTY_NOTICES.md","release.json")) {
        Copy-Item -LiteralPath (Join-Path $Project $name) -Destination $package
    }
    if ($SigningThumbprint) {
        Set-LocalDocShiftSignature -File "$package\LocalDocShift.exe" -Thumbprint $SigningThumbprint -Store $SigningStore -SignToolPath $SignToolPath -TimestampUrl $TimestampUrl
    }
    Test-LocalDocShiftSignature -File "$package\LocalDocShift.exe" -ExpectedThumbprint $SigningThumbprint -RequireSigned:$RequireSigned
    $evidence = New-Item -ItemType Directory -Force "$package\engine\compliance"
    Copy-Item -LiteralPath "$Project\licenses\VC-RUNTIME.txt" -Destination $evidence.FullName
    $pins = Get-Content -LiteralPath "$PSScriptRoot\binary-pins.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $signatures = [ordered]@{}
    foreach ($key in $pins.PSObject.Properties) {
        $file = Join-Path $package $key.Name
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $key.Value) {
            throw "组件校验失败，请复核版本、发行来源与固定摘要：$($key.Name)"
        }
        if ($file -match '\.(exe|com|bin|dll|pyd)$') {
            $sig = Get-AuthenticodeSignature -LiteralPath $file
            if ($sig.Status -notin 'Valid','NotSigned' -or
                ($key.Name -like 'engine/libreoffice/*' -and $sig.Status -ne 'Valid')) {
                throw "签名校验未通过：$($key.Name) $($sig.Status)"
            }
            $signatures[$key.Name] = [string]$sig.Status
        }
    }
    $signatures['LocalDocShift.exe'] = [string](Get-AuthenticodeSignature -LiteralPath "$package\LocalDocShift.exe").Status
    $signatures | ConvertTo-Json | Set-Content -LiteralPath "$evidence\signatures.json" -Encoding ASCII
    Copy-Item -LiteralPath "$PSScriptRoot\binary-pins.json" -Destination $evidence.FullName
    if ($ReviewKit) {
        if (!$VisualStudioRoot) { throw '请指定 VisualStudioRoot' }
        Invoke-LocalDocShiftPython scripts\prepare_review.py $package $ReviewKit $VisualStudioRoot
    }
    Invoke-LocalDocShiftPython scripts\collect-compliance.py $package
    Invoke-LocalDocShiftPython scripts\check-package.py $package
    $inventoryHash=(Get-FileHash -LiteralPath "$package\engine\compliance\inventory.json" -Algorithm SHA256).Hash
    Write-Host "Inventory SHA256: $inventoryHash"
    Invoke-LocalDocShiftPython scripts\portable.py $package $dist
    Write-Host "本地候选包已生成，未上传。发布前请完成来源与授权复核：$dist"
    if ($Deploy) { & "$PSScriptRoot\install-release.ps1" -ExpectedThumbprint $SigningThumbprint -RequireSigned:$RequireSigned -ExpectedInventoryHash $inventoryHash }
} finally {
    Pop-Location
}
