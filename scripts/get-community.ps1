$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
$ProgressPreference='SilentlyContinue'
$source='https://huggingface.co/happyme531/Qwen3.5-4B-W4A8-Mixed-QQQ-Rot-RK3588/resolve/1c568f0f49451e950ee31c1f04b39e9d0c2957d5'
New-Item -ItemType Directory -Force cache/community | Out-Null
foreach ($item in (Get-Content logs/community-manifest.json -Raw | ConvertFrom-Json | Where-Object type -eq file)){
    if ($item.path -notmatch '^[A-Za-z0-9._-]+$' -or $item.path -in '.','..') { throw "Invalid manifest path" }
    $file="cache/community/$($item.path)"
    if (!(Test-Path $file) -or (Get-Item $file).Length -ne $item.size) {
        Invoke-WebRequest "$source/$($item.path)?download=true" -OutFile $file -Resume -MaximumRetryCount 3
    }
    if ($item.lfs -and (Get-FileHash $file).Hash -ne $item.lfs.oid){throw "Invalid digest $file"}
}
ssh firefly 'mkdir -p ~/models/community'
$files = Get-Content logs/community-manifest.json -Raw | ConvertFrom-Json | Where-Object { $_.type -eq 'file' -and $_.path -ne '.gitattributes' } | ForEach-Object { "cache/community/$($_.path)" }
scp @files firefly:models/community/
Get-Content fixtures/community.sha256 | ssh firefly 'cd models/community && tr -d "\r" | sha256sum -c -'
