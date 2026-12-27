[CmdletBinding()]
param([switch]$VerifyExisting,[switch]$RequireSigned,[string]$ExpectedThumbprint,
      [string]$ExpectedInventoryHash, [string]$Archive, [string]$ExpectedSha256,
      [string]$DestinationParent='D:\', [string]$ShortcutDirectory, [switch]$Update)

# 用于最终用户的 ZIP 分支。仅使用 Windows PowerShell、.NET 和系统组件。
function Install-PortableArchive {
    param([string]$Archive, [string]$ExpectedSha256, [string]$DestinationParent,
          [string]$ShortcutDirectory, [switch]$Update)
    $ErrorActionPreference = 'Stop'
    if ($DestinationParent -notmatch '^[Dd]:[\\/]') {throw '请选择 D 盘的绝对路径，不要在 C 盘运行。'}
    if (!(Test-Path -LiteralPath $DestinationParent -PathType Container)) {throw 'D 盘目标父目录不存在，请先创建可写目录。'}
    $parent = (Get-Item -LiteralPath $DestinationParent).FullName
    for ($p=Get-Item -LiteralPath $parent; $null -ne $p; $p=$p.Parent) {
        if ($p.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw '目标目录被重定向，请使用 D 盘普通目录。'}
    }
    $target = Join-Path $parent 'LocalDocShift'
    $exe = Join-Path $target 'LocalDocShift.exe'
    if (!$ShortcutDirectory) { $ShortcutDirectory = [Environment]::GetFolderPath('DesktopDirectory') }
    if (!$ShortcutDirectory -or !(Test-Path -LiteralPath $ShortcutDirectory -PathType Container)) {
        throw '找不到当前桌面，请检查 Windows 桌面位置和写入权限。'
    }
    $link = Join-Path $ShortcutDirectory '文档转档助手.lnk'
    if ($ExpectedSha256 -notmatch '^[0-9a-fA-F]{64}$') {throw '请从可信发布说明复制完整的 64 位 SHA-256。'}
    if (!$Archive -or !(Test-Path -LiteralPath $Archive -PathType Leaf)) {throw '找不到 ZIP，请检查下载是否完成及文件路径。'}
    $file=(Get-Item -LiteralPath $Archive).FullName
    if ($file.StartsWith($target+'\',[StringComparison]::OrdinalIgnoreCase)) {throw '请把下载的 ZIP 移到现有安装目录外。'}
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $ExpectedSha256) {
        throw 'SHA-256 不符，已停止。请重新从可信 Release 下载，切勿运行该文件。'
    }
    $shell=New-Object -ComObject WScript.Shell
    if (Test-Path -LiteralPath $link) {
        if (((Get-Item -LiteralPath $link -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            $shell.CreateShortcut($link).TargetPath -ne $exe) {throw '同名快捷方式指向其他位置，请先核对，未覆盖。'}
    }
    $existing=Test-Path -LiteralPath $target
    $payload=@('LocalDocShift.exe','README.md','THIRD_PARTY_NOTICES.md','release.json','LICENSE','engine','_internal')
    if ($existing) {
        if (((Get-Item -LiteralPath $target -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            !(Test-Path -LiteralPath $exe -PathType Leaf) -or !(Test-Path -LiteralPath "$target\release.json") -or
            (Get-Content -LiteralPath "$target\release.json" -Raw -Encoding UTF8|ConvertFrom-Json).app -ne 'LocalDocShift') {
            throw '无法识别已有安装，请勿直接覆盖。'
        }
        if (Test-Path -LiteralPath "$target\data\tmp\running.lock") {throw '程序正在运行或仍持有锁，请先退出程序。'}
        if (!$Update) {throw '已有安装。请先询问用户是否更新，确认关闭程序且同意备份后再加 -Update。'}
        if (Get-ChildItem -LiteralPath $target -Recurse -Force -Attributes ReparsePoint | Select-Object -First 1) {
            throw '旧目录含重定向项，请人工核对后迁移。'
        }
    }
    $id=[Guid]::NewGuid().ToString('N')
    $stage=Join-Path $parent ('.lds-'+$id)
    $new=Join-Path $stage 'LocalDocShift'
    $backup=Join-Path $parent ('LocalDocShift-backup-'+$id)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $stream=[IO.File]::Open($file,'Open','Read','Read')
    try {
        if ((Get-FileHash -InputStream $stream -Algorithm SHA256).Hash -ne $ExpectedSha256) {throw '压缩包已改变，请重新下载。'}
        $stream.Position=0
        $zip=[IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Read,$true)
        try {
            $terms = $zip.GetEntry('LocalDocShift/engine/compliance/VC-RUNTIME.txt')
            if (!$terms -or $terms.Length -gt 32768) {throw '缺少有效的运行库条款。'}
            $data = $terms.Open()
            try {
                $memory = [IO.MemoryStream]::new()
                $data.CopyTo($memory)
                $memory.Position = 0
                if ((Get-FileHash -InputStream $memory -Algorithm SHA256).Hash -ne '4f92b28236f56a725ef0d2023907f5238bd3a3b3c4e3c08decd117737ad68c6b') {
                    throw '运行库条款摘要不匹配，请核对安装脚本版本。'
                }
                $message = [Text.Encoding]::UTF8.GetString($memory.ToArray())
            } finally { $data.Dispose() }
            Add-Type -AssemblyName System.Windows.Forms
            $answer = [Windows.Forms.MessageBox]::Show($message,'文档转档助手 · 安装者确认','YesNoCancel','Question','Button2')
            if ($answer -ne 'Yes') {throw '未同意运行库条款，已取消。'}
            foreach ($entry in $zip.Entries) {
                $key=$entry.FullName
                if (!$key.StartsWith('LocalDocShift/') -or $key -match '[:\\]|(^|/)\.{1,2}(/|$)|//|[. ]/' -or
                    ($key -match '^LocalDocShift/(data|output)/.' ) -or
                    ($key -notmatch '^LocalDocShift/(engine/|_internal/|data/$|output/$)' -and
                     $key.Substring("LocalDocShift/".Length) -notin $payload)) {throw "包内路径异常：$key"}
            }
        } finally { $zip.Dispose() }
        [IO.Compression.ZipFile]::ExtractToDirectory($file,$stage)
    } catch {throw "解压或校验失败，请确认 D 盘空间、写权限与压缩包来源。$($_.Exception.Message)"}
    finally { $stream.Dispose() }
    foreach ($name in ($payload + @('engine\compliance\inventory.json','engine\libreoffice\program\soffice.com',
            'engine\ffmpeg\bin\ffmpeg.exe','engine\ffmpeg\bin\ffprobe.exe','engine\unlock-music\um.exe',
            '_internal\python314.dll','data','output'))) {
        if (!(Test-Path -LiteralPath (Join-Path $new $name))) {throw "缺少 $name，请重新核对下载包。"}
    }
    $meta=Get-Content -LiteralPath "$new\release.json" -Raw -Encoding UTF8|ConvertFrom-Json
    if ($meta.app -ne 'LocalDocShift' -or !$meta.portable -or $meta.version -notmatch '^\d+\.\d+\.\d+$') {throw '包内版本信息无效。'}
    if ($existing) {
        if (Test-Path -LiteralPath "$target\data\tmp\running.lock") {throw '请先退出程序再更新。'}
        [IO.Directory]::Move($target,$backup)
        Write-Host "完整原目录备份：$backup"
    }
    try {
        if ($existing) {
            foreach ($item in Get-ChildItem -LiteralPath $backup -Force) {
                if ($item.Name -in $payload) {continue}
                $dest=Join-Path $new $item.Name
                if ($item.PSIsContainer) {
                    & "$env:SystemRoot\System32\robocopy.exe" $item.FullName $dest /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
                    if ($LASTEXITCODE -ge 8) {throw "无法保留 $($item.Name)"}
                } else {Copy-Item -LiteralPath $item.FullName -Destination $dest -ErrorAction Stop}
            }
        }
        [IO.Directory]::Move($new,$target)
    } catch {
        if ($existing -and !(Test-Path -LiteralPath $target)) {[IO.Directory]::Move($backup,$target)}
        throw "安装失败，请检查空间、文件占用及备份。$($_.Exception.Message)"
    }
    [IO.Directory]::Delete($stage,$false)
    try {
        $sc=$shell.CreateShortcut($link)
        if ($sc.TargetPath -and $sc.TargetPath -ne $exe) {throw '快捷方式冲突'}
        $sc.TargetPath=$exe
        $sc.WorkingDirectory=$target
        $sc.IconLocation="$exe,0"
        $sc.Description='文档转档助手'
        $sc.Save()
        $check=$shell.CreateShortcut($link)
        if ($check.TargetPath -ne $exe -or $check.WorkingDirectory -ne $target) {throw '快捷方式校验未通过'}
    } catch {throw "程序已部署，桌面快捷方式创建失败。请检查权限并手动创建指向 $exe 的快捷方式。$($_.Exception.Message)"}
    Write-Host "已部署 v$($meta.version)：$exe"
}

if ($PSBoundParameters.ContainsKey('Archive')) {
    if ($RequireSigned -or $ExpectedThumbprint -or $ExpectedInventoryHash -or $VerifyExisting) {
        throw 'ZIP 模式只接受独立的 ExpectedSha256，不能替代严格签名安装。'
    }
    Install-PortableArchive $Archive $ExpectedSha256 $DestinationParent $ShortcutDirectory -Update:$Update
    return
}
if ($PSBoundParameters.ContainsKey('ExpectedSha256') -or $PSBoundParameters.ContainsKey('DestinationParent') -or $ShortcutDirectory) {
    throw '请使用 -Archive 指定下载的便携 ZIP。'
}
. "$PSScriptRoot\authenticode.ps1"
$ErrorActionPreference="Stop"
$Project=Split-Path -Parent $PSScriptRoot
$package=Join-Path $Project 'dist\LocalDocShift'
$exe='D:\LocalDocShift\LocalDocShift.exe'
$desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop -PathType Container)) {
    throw '找不到当前用户桌面，请检查系统桌面位置。'
}
$link = Join-Path $desktop '文档转档助手.lnk'
$env:TMP=$env:TEMP=$env:TMPDIR="$Project\.tmp"
$env:PYTHONNOUSERSITE="1"
$env:PYTHONDONTWRITEBYTECODE="1"
$env:PYTHONUTF8="1"
$python=Join-Path $Project '.venv\Scripts\python.exe'
function Set-LocalDocShiftShortcut {
$shell=New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $link) {
    if (((Get-Item -LiteralPath $link -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $shell.CreateShortcut($link).TargetPath -ne $exe) {
        throw '同名快捷方式指向其他位置，已停止。'
    }
}
if ($CheckOnly) {return}
if (-not (Test-Path -LiteralPath $link)) {
    $shortcut=$shell.CreateShortcut($link)
    $shortcut.TargetPath=$exe
    $shortcut.WorkingDirectory='D:\LocalDocShift'
    $shortcut.IconLocation="$exe,0"
    $shortcut.Description='文档转档助手'
    $shortcut.WindowStyle=1
    $shortcut.Save()
}
if ($shell.CreateShortcut($link).TargetPath -ne $exe) {throw '快捷方式检查失败，请检查桌面权限。'}
Write-Host "Verified: $link -> $exe"
}
$inventory="engine\compliance\inventory.json"
$inventoryHash=(Get-FileHash -LiteralPath (Join-Path $package $inventory) -Algorithm SHA256).Hash
if ($ExpectedInventoryHash -and $ExpectedInventoryHash -ne $inventoryHash) {throw 'Unexpected package inventory'}
if ($RequireSigned -and (-not $ExpectedThumbprint -or -not $ExpectedInventoryHash)) {
    throw 'Strict installation requires an independently approved signer and inventory hash'
}
if ((Test-Path -LiteralPath $exe) -and (Get-AuthenticodeSignature -LiteralPath $exe).Status -eq 'Valid' -and
    -not $ExpectedThumbprint) {
    $ExpectedThumbprint=(Get-AuthenticodeSignature -LiteralPath $exe).SignerCertificate.Thumbprint
}
Test-LocalDocShiftSignature -File (Join-Path $package 'LocalDocShift.exe') -ExpectedThumbprint $ExpectedThumbprint -RequireSigned:$RequireSigned
$CheckOnly=$true
Set-LocalDocShiftShortcut
& $python -B "$PSScriptRoot\check-package.py" $package
if ($LASTEXITCODE) { throw 'Release validation failed' }
$target='D:\LocalDocShift'
if ($VerifyExisting) {
    if ((Get-FileHash -LiteralPath $exe).Hash -ne (Get-FileHash -LiteralPath "$package\LocalDocShift.exe").Hash) {throw 'Installed executable mismatch'}
} elseif (-not (Test-Path -LiteralPath $target)) {
    New-Item -ItemType Directory -Path $target -ErrorAction Stop | Out-Null
    & "$env:SystemRoot\System32\robocopy.exe" $package $target /E /XJ /R:1 /W:1 /MT:8 /NFL /NDL /NJH /NP /XD "$package\data" "$package\output"
    if ($LASTEXITCODE -ge 8) { throw 'New installation copy failed' }
    foreach ($name in 'data','output','data\logs','data\lo-profile','data\cache','data\tmp') {
        [IO.Directory]::CreateDirectory((Join-Path $target $name)) | Out-Null
    }
} else {
    if (!$Update) {throw '已有安装。请询问用户，关闭程序并完整备份后再使用 -Update。'}
    & $python -B "$PSScriptRoot\deploy.py"
    if ($LASTEXITCODE) { throw 'Deployment stopped' }
}
& $python -B "$PSScriptRoot\check-package.py" $target
if ($LASTEXITCODE) { throw 'Installed package check failed' }
if ((Get-FileHash -LiteralPath (Join-Path $target $inventory) -Algorithm SHA256).Hash -ne $inventoryHash) {throw 'Installed inventory mismatch'}
Test-LocalDocShiftSignature -File $exe -ExpectedThumbprint $ExpectedThumbprint -RequireSigned:$RequireSigned
if (-not $VerifyExisting) {
    $CheckOnly=$false
    Set-LocalDocShiftShortcut
}
