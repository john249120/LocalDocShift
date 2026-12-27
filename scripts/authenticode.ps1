function Test-LocalDocShiftCodeUsage {
    param($Certificate)
    $oids=@($Certificate.Extensions | Where-Object { $_.Oid.Value -eq '2.5.29.37' } |
        ForEach-Object { $_.EnhancedKeyUsages } | ForEach-Object { $_.Value })
    return $oids -contains '1.3.6.1.5.5.7.3.3'
}
# Windows Authenticode. No certificate import, export or trust-store changes.
function Test-LocalDocShiftSignature {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$File,
          [string]$ExpectedThumbprint, [switch]$RequireSigned)
    $sig=Get-AuthenticodeSignature -LiteralPath $File -ErrorAction Stop
    if ($sig.Status -eq 'NotSigned' -and -not $RequireSigned -and -not $ExpectedThumbprint) {
        Write-Warning 'Unsigned local package. Publisher identity is not verified.'
        return
    }
    if ($sig.Status -ne 'Valid' -or -not $sig.SignerCertificate -or
        $sig.SignatureType -ne 'Authenticode') { throw "Invalid or missing Authenticode signature: $($sig.Status)" }
    if ($ExpectedThumbprint -and $sig.SignerCertificate.Thumbprint -ne $ExpectedThumbprint) {
        throw 'Unexpected code signing certificate'
    }
    if (($RequireSigned -or $ExpectedThumbprint) -and -not $sig.TimeStamperCertificate) {
        throw 'The release requires a trusted timestamp'
    }
    Write-Host "Verified Authenticode: $($sig.SignerCertificate.Thumbprint)"
}

function Set-LocalDocShiftSignature {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$File,
          [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$Thumbprint,
          [ValidateSet('CurrentUser','LocalMachine')][string]$Store='CurrentUser',
          [string]$SignToolPath, [string]$TimestampUrl)
    $url=$TimestampUrl -as [uri]
    if (-not $url -or -not $url.IsAbsoluteUri -or $url.Scheme -ne 'https' -or $url.UserInfo) {
        throw 'Specify an approved HTTPS RFC 3161 timestamp URL'
    }
    if (-not $SignToolPath -or -not [IO.Path]::IsPathRooted($SignToolPath) -or
        [IO.Path]::GetFileName($SignToolPath) -ne 'signtool.exe') {throw 'Specify the Windows SDK SignTool absolute path'}
    $tool=Get-AuthenticodeSignature -LiteralPath $SignToolPath -ErrorAction Stop
    if ($tool.Status -ne 'Valid' -or $tool.SignerCertificate.Subject -notmatch '(^|, )O=Microsoft Corporation(,|$)') {
        throw 'SignTool must have a valid Microsoft signature'
    }
    $cert=Get-Item -LiteralPath "Cert:\$Store\My\$Thumbprint" -ErrorAction Stop
    $now=Get-Date
    if (-not $cert.HasPrivateKey -or $cert.NotBefore -gt $now -or $cert.NotAfter -le $now -or
        -not (Test-LocalDocShiftCodeUsage $cert)) {
        throw 'A current code-signing certificate with access to its key is required'
    }
    $flags=@('sign','/s','My','/sha1',$Thumbprint,'/fd','SHA256','/tr',$url.AbsoluteUri,'/td','SHA256')
    if ($Store -eq 'LocalMachine') {$flags+='/sm'}
    & $SignToolPath @flags $File
    if ($LASTEXITCODE -ne 0) {throw 'Signing or timestamping failed'}
    & $SignToolPath verify /pa /all /tw $File
    if ($LASTEXITCODE -ne 0) {throw 'SignTool verification failed'}
    Test-LocalDocShiftSignature -File $File -ExpectedThumbprint $Thumbprint -RequireSigned
}

