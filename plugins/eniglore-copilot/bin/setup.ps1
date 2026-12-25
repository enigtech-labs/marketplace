# eniglore-copilot: add, replace or remove the eniglore-server MCP server in GitHub
# Copilot CLI's user configuration on Windows, %COPILOT_HOME% or
# %USERPROFILE%\.copilot\mcp-config.json. The twin of setup.sh.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Server HOST/PATH [-SecretFile FILE]
#   (-Server is required; there is no default)
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Remove
#
# The secret is read with Read-Host -AsSecureString or from -SecretFile. It
# is never taken as an argument and never printed. Other servers and
# settings in the file are kept.
[CmdletBinding(DefaultParameterSetName = 'Set')]
param(
    [Parameter(Mandatory = $true, ParameterSetName = 'Set')]
    [string]$Server,
    [Parameter(ParameterSetName = 'Set')]
    [string]$SecretFile,
    [Parameter(Mandatory = $true, ParameterSetName = 'Remove')]
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'

function Fail([string]$message) {
    [Console]::Error.WriteLine("EnigLore Notebook setup: $message")
    exit 2
}

if ($env:COPILOT_HOME) { $copilotHome = $env:COPILOT_HOME } else { $copilotHome = Join-Path $HOME '.copilot' }
$config = Join-Path $copilotHome 'mcp-config.json'

$data = New-Object PSObject
if (Test-Path -LiteralPath $config) {
    try {
        $data = [IO.File]::ReadAllText($config, [Text.Encoding]::UTF8) | ConvertFrom-Json
    } catch {
        Fail "$config is not readable JSON; nothing was changed"
    }
    if (-not ($data -is [System.Management.Automation.PSCustomObject])) {
        Fail "$config does not hold a JSON object; nothing was changed"
    }
}
if (-not $data.PSObject.Properties['mcpServers']) {
    $data | Add-Member -NotePropertyName mcpServers -NotePropertyValue (New-Object PSObject)
}
$servers = $data.mcpServers
if (-not ($servers -is [System.Management.Automation.PSCustomObject])) {
    Fail "mcpServers in $config is not an object; nothing was changed"
}

if ($Remove) {
    if (-not $servers.PSObject.Properties['eniglore-server']) {
        Write-Output "EnigLore Notebook: no eniglore-server entry in $config."
        exit 0
    }
    $servers.PSObject.Properties.Remove('eniglore-server')
    $message = "EnigLore Notebook: eniglore-server removed from $config. Restart Copilot CLI."
} else {
    if ($Server -match '://|\s|@|[?#]' -or
        $Server -cnotmatch '^[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$') {
        Fail '-Server must be HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp'
    }
    $url = "https://$Server"

    if ($SecretFile) {
        try { $item = Get-Item -LiteralPath $SecretFile -Force } catch { Fail "cannot read the secret file $SecretFile" }
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Fail "the secret file $SecretFile must be a regular file, not a link"
        }
        $secret = [IO.File]::ReadAllLines($item.FullName, [Text.Encoding]::UTF8) | Select-Object -First 1
    } else {
        $secure = Read-Host -AsSecureString 'EnigLore Server secret (not shown)'
        $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { $secret = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    }
    if ($null -eq $secret) { $secret = '' }
    $secret = $secret.TrimEnd("`r", "`n")
    if (-not $secret) { Fail 'the secret is empty; nothing was changed' }
    if ($secret -match '[\x00-\x1f\x7f]') { Fail 'the secret contains a control character; nothing was changed' }

    $entry = [ordered]@{
        type    = 'http'
        url     = $url
        headers = [ordered]@{ 'X-Ragbit-Secret' = $secret }
        tools   = @('*')
    }
    if ($servers.PSObject.Properties['eniglore-server']) { $servers.PSObject.Properties.Remove('eniglore-server') }
    $servers | Add-Member -NotePropertyName 'eniglore-server' -NotePropertyValue ([PSCustomObject]$entry)
    $message = "EnigLore Notebook: eniglore-server set in $config ($url). Restart Copilot CLI."
}

if (-not (Test-Path -LiteralPath $copilotHome)) {
    New-Item -ItemType Directory -Path $copilotHome -Force | Out-Null
}
$json = $data | ConvertTo-Json -Depth 32
$tmp = Join-Path $copilotHome (".mcp-config.{0}.tmp" -f [guid]::NewGuid().ToString('N'))
try {
    [IO.File]::WriteAllText($tmp, $json + "`n", (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $tmp -Destination $config -Force
} finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
}
$secret = $null
Write-Output $message
