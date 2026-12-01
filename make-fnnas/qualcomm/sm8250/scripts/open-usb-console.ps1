# SPDX-License-Identifier: GPL-2.0-only
[CmdletBinding()]
param(
    [string]$OutputPath,
    [switch]$AllBoots
)

$ErrorActionPreference = 'Stop'
if (-not $OutputPath) {
    $repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../../..')).Path
    $fileName = 'umi-usb-{0}.log' -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
    $OutputPath = Join-Path (Join-Path $repo 'out') $fileName
}
$outputFile = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
[void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($outputFile))
$python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$capture = Join-Path $PSScriptRoot 'capture-usb-console.py'

# Encode the child command with literal paths so spaces and apostrophes work.
function ConvertTo-PSLiteral([string]$Value) {
    return "'" + $Value.Replace("'", "''") + "'"
}
$modeArgument = if ($AllBoots) { ' --all-boots' } else { '' }
$command = @"
`$Host.UI.RawUI.WindowTitle = 'Umi USB ACM - live journal'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new(`$false)
& $(ConvertTo-PSLiteral $python) -u $(ConvertTo-PSLiteral $capture) $(ConvertTo-PSLiteral $outputFile) --display --split-journal$modeArgument
if (`$LASTEXITCODE -ne 0) { [void](Read-Host 'Capture failed. Press Enter to close') }
"@
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
$windowsPowerShell = (Get-Command powershell.exe -CommandType Application).Source
$terminal = Get-Command wt.exe -CommandType Application -ErrorAction SilentlyContinue
if ($terminal) {
    & $terminal.Source -w new new-tab --title 'Umi USB ACM - live journal' powershell.exe -NoProfile -EncodedCommand $encoded
} else {
    Start-Process -FilePath $windowsPowerShell -ArgumentList @('-NoProfile', '-EncodedCommand', $encoded) -WindowStyle Normal
}
Write-Host "Capture: $outputFile"
