$project=Split-Path -Parent $PSScriptRoot
. "$project\scripts\authenticode.ps1"
function Assert-Rejected([scriptblock]$Action,[string]$Pattern) {
    try { & $Action } catch {
        if ($_.Exception.Message -notmatch $Pattern) {throw}
        return
    }
    throw "Expected rejection: $Pattern"
}
foreach ($file in 'authenticode.ps1','build-release.ps1','install-release.ps1') {
    $tokens=$null
    $errors=$null
    [void][System.Management.Automation.Language.Parser]::ParseFile("$project\scripts\$file",[ref]$tokens,[ref]$errors)
    if ($errors.Count) {throw $errors[0]}
}
$fixture="$project\scripts\authenticode.ps1"
$fake='0'*40
Test-LocalDocShiftSignature -File $fixture
Assert-Rejected {Test-LocalDocShiftSignature -File $fixture -RequireSigned} 'missing Authenticode'
Assert-Rejected {Test-LocalDocShiftSignature -File $fixture -ExpectedThumbprint $fake} 'missing Authenticode'
Assert-Rejected {Set-LocalDocShiftSignature -File $fixture -Thumbprint $fake -TimestampUrl "http://example.invalid"} 'HTTPS'
Assert-Rejected {Set-LocalDocShiftSignature -File $fixture -Thumbprint $fake -TimestampUrl "https://example.invalid"} 'absolute path'
$sample="$project\dist\LocalDocShift\engine\libreoffice\program\soffice.bin"
Test-LocalDocShiftSignature -File $sample
Assert-Rejected {Test-LocalDocShiftSignature -File $sample -ExpectedThumbprint $fake} 'Unexpected code signing'
Write-Host 'PASS: PowerShell parsing, unsigned policy, invalid signer, timestamp / SDK input, trusted signed control'
Assert-Rejected {& "$project\scripts\build-release.ps1" -RequireSigned} 'thumbprint is required'
$result=Get-AuthenticodeSignature -LiteralPath "$project\dist\LocalDocShift\LocalDocShift.exe"
if ($result.Status -eq 'NotSigned') {
    Assert-Rejected {Test-LocalDocShiftSignature -File "$project\dist\LocalDocShift\LocalDocShift.exe" -RequireSigned} 'missing Authenticode'
}
Write-Host 'PASS: strict release preflight'

$control=(Get-AuthenticodeSignature -LiteralPath $sample).SignerCertificate
if (-not (Test-LocalDocShiftCodeUsage $control)) {throw "EKU false negative"}
if (Test-LocalDocShiftCodeUsage ([pscustomobject]@{Extensions=@()})) {throw "EKU false positive"}
Write-Host "PASS: explicit code signing usage"
