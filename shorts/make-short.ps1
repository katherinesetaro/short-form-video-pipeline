<#
Script file -> Fish Audio voice -> word timing -> vertical Short (brand look from a brand.json).
  .\make-short.ps1 -Script "C:\path\script.txt" [-Out "C:\path\short.mp4"] [-Audio "C:\path\existing.mp3"] [-BrandJson brand.json] [-Work .\work]
Needs env vars FISH_API_KEY and FISH_VOICE_ID (unless -Audio is given). Without them voice.py falls back to a free edge-tts voice.
#>
param(
  [Parameter(Mandatory)][string]$Script,
  [string]$Out,
  [string]$Audio,
  [string]$BrandJson = (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\examples\brand.example.json'),
  [string]$Work = (Join-Path $PWD 'work')
)
$ErrorActionPreference = 'Stop'
$env:BRAND_JSON = (Resolve-Path $BrandJson).Path
New-Item -ItemType Directory -Force $Work | Out-Null
if (-not $Out) { $Out = Join-Path $Work ((Get-Date -Format 'yyyy-MM-dd') + '-' + [IO.Path]::GetFileNameWithoutExtension($Script) + '.mp4') }
if (-not $env:FISH_API_KEY) { $env:FISH_API_KEY = [Environment]::GetEnvironmentVariable('FISH_API_KEY','User') }
if (-not $env:FISH_VOICE_ID) { $env:FISH_VOICE_ID = [Environment]::GetEnvironmentVariable('FISH_VOICE_ID','User') }
$skill = Split-Path -Parent $MyInvocation.MyCommand.Path
$work  = (Resolve-Path $Work).Path
$py    = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
$Script = (Resolve-Path $Script).Path
$Out = [IO.Path]::GetFullPath($Out)
Set-Location $work
if (-not $Audio) {
  $Audio = "$work\voice_latest.mp3"
  & $py "$skill\voice.py" $Script $Audio; if ($LASTEXITCODE) { throw 'voice step failed' }
} else { $Audio = (Resolve-Path $Audio).Path }
& $py "$skill\transcribe.py" $Audio | Out-Null; if ($LASTEXITCODE) { throw 'timing step failed' }
& $py "$skill\build_auto.py" $Script $Audio $Out; if ($LASTEXITCODE) { throw 'render step failed' }
"DONE: $Out"
