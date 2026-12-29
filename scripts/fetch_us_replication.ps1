# User-local acquisition only. No API key, account or paid provider required.
# Run from any location via PowerShell; inputs remain inside ignored data/external.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$base = 'https://huggingface.co/datasets/syncster-data/historical-market-data/resolve/main'
$hashes = @{
  SPY = '267e48ab348dcf71003d73247e7ac692c5c73fab176db9bd2248cdd16f0a2f2a'
  QQQ = 'e414fef5b94c8b66c58007fb5bbd4368d883d1a9abad8cb944e3426cfd5f8487'
}
function Receive-File($url,$target,$sha) {
    if (Test-Path -LiteralPath $target) {
        if ($sha -and (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $sha) {
            throw "Existing underlying checksum mismatch: $target"
        }
        Write-Host "Already exists: $target (verify structure before use)"
        return
    }
    Write-Host "Downloading $target"
    $partial = "$target.partial"
    & curl.exe --fail --location --retry 2 --output $partial $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $url" }
    $stream = [IO.File]::OpenRead($partial)
    try {
        if ($stream.Length -lt 8) { throw "Incomplete parquet: $partial" }
        $bytes = New-Object byte[] 4
        [void]$stream.Read($bytes,0,4)
        if ([Text.Encoding]::ASCII.GetString($bytes) -ne 'PAR1') { throw "Invalid parquet header: $partial" }
        [void]$stream.Seek(-4,[IO.SeekOrigin]::End)
        [void]$stream.Read($bytes,0,4)
        if ([Text.Encoding]::ASCII.GetString($bytes) -ne 'PAR1') { throw "Invalid parquet footer: $partial" }
    } finally { $stream.Dispose() }
    if ($sha -and (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -ne $sha) {
        throw "Checksum mismatch: $partial"
    }
    Move-Item -LiteralPath $partial -Destination $target
}
foreach ($symbol in @('SPY','QQQ')) {
    $folder = Join-Path $root "data/external/us_replication/$symbol"
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $letter = $symbol.Substring(0,1)
    Receive-File "$base/data/stocks/1m/$letter/$symbol.parquet" (Join-Path $folder 'underlying.parquet') $hashes[$symbol]
    foreach ($year in 2017..2020) {
        Receive-File "$base/data/options/1m/$symbol/$year.parquet" (Join-Path $folder "$year.parquet") ''
    }
}
Write-Host 'Acquisition complete. Schema and coverage checks are still required.'
