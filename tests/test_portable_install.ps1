# 仅使用 D 盘临时目录、空占位组件和临时快捷方式。不会启动占位 EXE。
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
if ([IO.Path]::GetPathRoot($project) -ne 'D:\') {throw '请在 D 盘项目副本执行此测试。'}
$root = Join-Path $project ('.tmp\install-test-' + [guid]::NewGuid().ToString('N'))
$source = "$root\source\LocalDocShift"
$target = "$root\LocalDocShift"
$desk = "$root\desktop"
$zip = "$root\sample.zip"
$installer = "$project\scripts\install-release.ps1"
foreach ($dir in $source,$desk,"$source\data","$source\output") {
    [void][IO.Directory]::CreateDirectory($dir)
}
foreach ($file in 'LocalDocShift.exe','README.md','THIRD_PARTY_NOTICES.md','LICENSE',
         'engine\compliance\inventory.json','engine\libreoffice\program\soffice.com',
         'engine\ffmpeg\bin\ffmpeg.exe','engine\ffmpeg\bin\ffprobe.exe','engine\unlock-music\um.exe',
         '_internal\python314.dll') {
    $path = Join-Path $source $file
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
    [IO.File]::WriteAllText($path,'synthetic')
}
[IO.File]::WriteAllText("$source\release.json",'{"app":"LocalDocShift","version":"1.4.0","portable":true}')
Copy-Item "$project\licenses\VC-RUNTIME.txt" "$source\engine\compliance"
# Only the synthetic installer copy uses a stub. Never run the production dialog in CI.
$original = [IO.File]::ReadAllText($installer)
$installer = "$root\mock-install.ps1"
$pattern = '(?m)^ +\$answer = \[Windows.Forms.MessageBox\]::Show.*$'
if ([regex]::Matches($original,$pattern).Count -ne 1) {throw '无法定位安装确认框'}
[IO.File]::WriteAllText($installer,($original -replace $pattern,'            $$answer = "No"'),[Text.Encoding]::UTF8)
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory("$root\source",$zip)
$sha=(Get-FileHash -LiteralPath $zip).Hash
$options=@{Archive=$zip;ExpectedSha256=$sha;DestinationParent=$root;ShortcutDirectory=$desk}
function Assert-PortableFailure([scriptblock]$Action,[string]$Expected) {
    try {& $Action} catch {if ($_.Exception.Message -notmatch $Expected){throw};return}
    throw "应拒绝操作：$Expected"
}
Assert-PortableFailure {& $installer -Archive $zip -DestinationParent 'C:\' -ExpectedSha256 $sha} 'D 盘'
Assert-PortableFailure {& $installer -Archive $zip -DestinationParent $root -ShortcutDirectory $desk -ExpectedSha256 ('0'*64)} 'SHA-256'
Assert-PortableFailure {& $installer -Archive "$root\missing.zip" -DestinationParent $root -ShortcutDirectory $desk -ExpectedSha256 $sha} '找不到 ZIP'
Assert-PortableFailure {& $installer @options} '未同意'
[IO.File]::WriteAllText($installer,($original -replace $pattern,'            $$answer = "Yes"'),[Text.Encoding]::UTF8)
if (Test-Path $target) {throw '校验失败时不应写入目标'}
& $installer @options
$link=(New-Object -ComObject WScript.Shell).CreateShortcut("$desk\文档转档助手.lnk")
if ($link.TargetPath -ne "$target\LocalDocShift.exe" -or $link.WorkingDirectory -ne $target -or $link.IconLocation -notlike "$target\LocalDocShift.exe*") {throw '快捷方式错误'}
foreach ($file in 'data\settings.json','output\example.txt','other.txt') {
    [IO.File]::WriteAllText("$target\$file",'keep')
}
Assert-PortableFailure {& $installer @options} '先询问'
[void][IO.Directory]::CreateDirectory("$target\data\tmp")
$lock="$target\data\tmp\running.lock"
[IO.File]::WriteAllText($lock,'test')
Assert-PortableFailure {& $installer @options -Update} '先退出'
Remove-Item -LiteralPath $lock
& $installer @options -Update
$backups=@(Get-ChildItem -LiteralPath $root -Directory -Filter 'LocalDocShift-backup-*')
if ($backups.Count -ne 1) {throw '未保留原目录'}
foreach ($folder in $target,$backups[0].FullName) {
    foreach ($file in 'data\settings.json','output\example.txt','other.txt') {
        if ([IO.File]::ReadAllText("$folder\$file") -ne 'keep') {throw "更新丢失 $file"}
    }
}
Write-Host 'PASS 路径、缺包、错误摘要、首次安装、快捷方式、重复保护、占用保护、确认更新、备份与用户数据保留'
