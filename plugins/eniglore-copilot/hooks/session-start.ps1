# eniglore-copilot plugin: sessionStart hook for GitHub Copilot CLI on Windows.
# The twin of session-start.sh (same notices, same output).
#
# Usage: session-start.ps1 ROLE
#
# Writes one {"type":"progress","message":...} line per notice, then one JSON
# object whose additionalContext holds the notebook policy and the notices.
# It only reads files, writes nothing, makes no network request, never
# outputs the X-Ragbit-Secret value and always exits 0.
param([string]$Role = 'copilot-cli')

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}

function Write-Json($value) {
    [Console]::Out.WriteLine(($value | ConvertTo-Json -Compress -Depth 4))
}

function Get-Policy($root, $role) {
    $file = Join-Path $root 'policy\notebook-policy.md'
    $text = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8) -replace "`r`n", "`n"
    $text = $text.TrimEnd("`n")
    $text = $text.Replace('{{ROLE}}', $role)
    $text = $text.Replace('{{SEARCH_SKILL}}', 'eniglore-search')
    return $text.Replace('{{CONTRIBUTE_SKILL}}', 'eniglore-contribute')
}

try {
    if ($Role -cnotmatch '^[a-z0-9-]{1,32}$') { $Role = 'copilot-cli' }
    try { [void][Console]::In.ReadToEnd() } catch {}

    $root = Split-Path -Parent $PSScriptRoot
    if ($env:COPILOT_HOME) { $copilotHome = $env:COPILOT_HOME } else { $copilotHome = Join-Path $HOME '.copilot' }
    $config = Join-Path $copilotHome 'mcp-config.json'

    $entry = $null
    $older = @()
    $ragbit = $null
    try {
        $data = [IO.File]::ReadAllText($config, [Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($data -is [System.Management.Automation.PSCustomObject] -and $data.PSObject.Properties['mcpServers']) {
            $servers = $data.mcpServers
            if ($servers -is [System.Management.Automation.PSCustomObject]) {
                if ($servers.PSObject.Properties['eniglore-server']) { $entry = $servers.'eniglore-server' }
                if ($servers.PSObject.Properties['ragbitd']) { $older += "its server 'ragbitd' in $config (copilot mcp remove ragbitd)" }
                if ($servers.PSObject.Properties['ragbit']) { $ragbit = $servers.ragbit }
            }
        }
    } catch {}

    try {
        $settings = [IO.File]::ReadAllText((Join-Path $copilotHome 'settings.json'), [Text.Encoding]::UTF8)
        if ($settings -cmatch '"(ragbit-copilot@[A-Za-z0-9._-]+)"\s*:\s*true') { $older = @("the plugin $($Matches[1]) (copilot plugin uninstall $($Matches[1]))") + $older }
    } catch {}

    $notices = @()
    $setupPs = Join-Path $root 'bin\setup.ps1'
    if ($null -eq $entry) {
        $notices += "EnigLore Notebook: Copilot has no eniglore-server MCP server yet. Run powershell -ExecutionPolicy Bypass -File '$setupPs' -Server HOST/PATH (Linux, macOS: sh '$root/bin/setup.sh' --server HOST/PATH), enter your EnigLore Server secret, then restart Copilot CLI."
    } else {
        $url = ''
        if ($entry -is [System.Management.Automation.PSCustomObject] -and $entry.PSObject.Properties['url']) { $url = [string]$entry.url }
        if ($url -cnotmatch '^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$') {
            if ($url.Contains('@')) { $shown = '(hidden)' } else { $shown = $url }
            $notices += "EnigLore Notebook: the eniglore-server URL '$shown' in $config is not https://HOST[:PORT][/PATH]. Run setup again with -Server HOST/PATH: powershell -ExecutionPolicy Bypass -File '$setupPs' -Server HOST/PATH."
        }
    }
    if ($null -ne $ragbit) {
        $notices += "EnigLore Notebook: the ragbit-client server 'ragbit' is still in $config. Remove it as described in $(Join-Path $root 'MIGRATION.md')."
    }

    if ($older.Count -gt 0) {
        $notices += "EnigLore Notebook: the older ragbit-copilot connection is still active, which gives two sets of notebook tools. Remove $($older -join ' and '); see $(Join-Path $root 'MIGRATION.md')."
    }

    $ctx = Get-Policy $root $Role
    $first = $true
    foreach ($notice in $notices) {
        Write-Json ([ordered]@{ type = 'progress'; message = $notice })
        if ($first) { $ctx += "`n`n" } else { $ctx += "`n" }
        $first = $false
        $ctx += "$notice Tell the user this notice at the start of your first reply."
    }
    Write-Json ([ordered]@{ additionalContext = $ctx })
} catch {
    try { Write-Json ([ordered]@{ additionalContext = (Get-Policy (Split-Path -Parent $PSScriptRoot) 'copilot-cli') }) }
    catch { [Console]::Out.WriteLine('{}') }
}
exit 0
