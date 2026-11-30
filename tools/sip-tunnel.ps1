<#
.SYNOPSIS
Routes only the VoIP.ms SIP range through a WireGuard tunnel.

.DESCRIPTION
A full-tunnel VPN moves every packet, which is what starves the local voice agent and the
dashboard of a working connection. This keeps the tunnel up but narrows AllowedIPs to the
VoIP.ms network, so browser SIP traffic leaves from the VPN exit while everything else keeps
using the normal connection.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File tools\sip-tunnel.ps1 -Config "$env:USERPROFILE\Downloads\proton-nl.conf"
#>
param(
    [Parameter(Mandatory = $true)][string]$Config,
    [string]$Name = "voipms-split",
    # VoIP.ms SIP POPs and the WebSocket front end all live inside this range.
    [string]$AllowedIPs = "208.100.60.0/22"
)

$ErrorActionPreference = "Stop"
$source = (Resolve-Path -LiteralPath $Config).Path
$lines = Get-Content -LiteralPath $source
if (-not ($lines -match '^\s*\[Peer\]')) {
    throw "$source has no [Peer] section, so it is not a WireGuard client config."
}

$out = New-Object System.Collections.Generic.List[string]
$section = ""
$sawAllowed = $false
$sawKeepalive = $false

foreach ($line in $lines) {
    $trim = $line.Trim()
    if ($trim -match '^\[(.+)\]$') {
        if ($section -eq "Peer" -and -not $sawAllowed) { $out.Add("AllowedIPs = $AllowedIPs") }
        if ($section -eq "Peer" -and -not $sawKeepalive) { $out.Add("PersistentKeepalive = 25") }
        $section = $Matches[1]
        $out.Add($trim)
        continue
    }
    if ($section -eq "Peer" -and $trim -match '^AllowedIPs\s*=') {
        $out.Add("AllowedIPs = $AllowedIPs")
        $sawAllowed = $true
        continue
    }
    if ($section -eq "Peer" -and $trim -match '^PersistentKeepalive\s*=') {
        $out.Add("PersistentKeepalive = 25")
        $sawKeepalive = $true
        continue
    }
    # The provider's DNS servers would be probed over a link that only carries one subnet.
    if ($section -eq "Interface" -and $trim -match '^DNS\s*=') { continue }
    $out.Add($line)
}
if ($section -eq "Peer" -and -not $sawAllowed) { $out.Add("AllowedIPs = $AllowedIPs") }
if ($section -eq "Peer" -and -not $sawKeepalive) { $out.Add("PersistentKeepalive = 25") }

$target = Join-Path $env:USERPROFILE "WireGuard\$Name.conf"
New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
Set-Content -LiteralPath $target -Value $out -Encoding ASCII
Write-Output "Wrote $target with AllowedIPs = $AllowedIPs"

$wireguard = Join-Path $env:ProgramFiles "WireGuard\wireguard.exe"
if (-not (Test-Path $wireguard)) { throw "WireGuard is not installed. Run: winget install WireGuard.WireGuard" }

# Installing a tunnel service always needs elevation; Windows shows one UAC prompt.
$proc = Start-Process -FilePath $wireguard -ArgumentList "/installtunnelservice", "`"$target`"" -Verb RunAs -PassThru
$proc.WaitForExit()
Write-Output "Tunnel install exit code: $($proc.ExitCode)"
