<#
Purpose: test of scripts/remote_usb/laptop_setup.ps1 with simulated Windows commands (firewall, winget, usbipd). Changes nothing real.
Usage:   pwsh -NoProfile -File scripts/check_laptop_setup.ps1      Output: stdout; exit 1 at the first failure.
Limits:  proves the order and the undo, not the behaviour of Windows itself; the SSH option is not covered.
#>
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'remote_usb/laptop_setup.ps1'
$root = Join-Path ([IO.Path]::GetTempPath()) "laptop-setup-$PID"
$env:ProgramData = "$root/data"; $env:ProgramFiles = "$root/programs"; $env:COMPUTERNAME = 'TESTLAPTOP'
New-Item -ItemType Directory -Force "$env:ProgramData", "$env:ProgramFiles/usbipd-win" | Out-Null
$global:Rules = @{}; $global:Calls = @(); $global:Stubborn = $false
$program = Join-Path $env:ProgramFiles 'usbipd-win\usbipd.exe'
$fake = @'
#!/bin/sh
f="$(dirname "$0")/policies"; touch "$f"
case "$1 $2" in
  "--version "*) echo "5.3.0+1";;
  "policy list") cat "$f";;
  "policy add") echo "0000000$(($(wc -l < "$f")+1))-1111-2222-3333-444444444444 Allow AutoBind $8" >> "$f";;
  "policy remove") grep -v "$4" "$f" > "$f.n"; mv "$f.n" "$f";;
esac
'@
function New-Rule($Name, $On, $From) { [pscustomobject]@{ Name = $Name; DisplayName = $Name; Enabled = $On; Direction = 'Inbound'; Action = 'Allow'; Port = '3240'; LocalPort = '3240'; From = $From } }
function global:winget { $global:Calls += "winget $args"
    if ($args[0] -eq 'install') { Set-Content $program $fake; chmod +x $program; $global:Rules['usbipd'] = New-Rule 'usbipd' 'True' 'LocalSubnet' }
    if ($args[0] -eq 'uninstall') { Remove-Item $program; $global:Rules.Remove('usbipd') } }
function global:Get-NetAdapter { [pscustomobject]@{ Name = 'Tailscale'; InterfaceDescription = 'Tailscale Tunnel'; Status = 'Up' } }
function global:Get-NetFirewallPortFilter { $global:Rules.Values }
function global:Get-NetFirewallApplicationFilter { }
function global:Get-NetFirewallRule { param([Parameter(ValueFromPipeline)]$InputObject, $DisplayName)
    process { if ($InputObject) { $InputObject } elseif ($DisplayName -and $global:Rules[$DisplayName]) { $global:Rules[$DisplayName] } } }
function global:Disable-NetFirewallRule { param($Name) if (-not $global:Stubborn) { $global:Rules[$Name].Enabled = 'False' } }
function global:Enable-NetFirewallRule { param($Name, $ErrorAction) if ($global:Rules[$Name]) { $global:Rules[$Name].Enabled = 'True' } }
function global:Remove-NetFirewallRule { param([Parameter(ValueFromPipeline)]$InputObject) process { if ($InputObject) { $global:Rules.Remove($InputObject.Name) } } }
function global:New-NetFirewallRule { param($DisplayName, $Direction, $Action, $Protocol, $LocalPort, $RemoteAddress, $InterfaceAlias, $Profile)
    $global:Rules[$DisplayName] = New-Rule $DisplayName 'True' "$($RemoteAddress -join ' ')@$InterfaceAlias" }
function global:Get-NetFirewallProfile { [pscustomobject]@{ Name = 'Public'; Enabled = 'True' } }

# The script asks Windows whether it runs as administrator; the test copy answers yes.
$copy = "$root/laptop_setup.ps1"
(Get-Content $script -Raw) -replace '(?s)function Test-Administrator \{.*?\n\}', 'function Test-Administrator { $true }' | Set-Content $copy
$arguments = @{ PcAddress = '100.64.0.1,fd7a:115c:a1e0::1'; HardwareId = '057e:3000,04e8:6860' }
function Require($Condition, $Text) { if (-not $Condition) { Write-Host "FAIL $Text"; exit 1 }; Write-Host "PASS $Text" }
function Get-Policies { if (Test-Path "$env:ProgramFiles/usbipd-win/policies") { @(Get-Content "$env:ProgramFiles/usbipd-win/policies") } else { @() } }
function Test-Fails([hashtable]$With) { try { & $copy @With | Out-Null; $false } catch { $true } }
try {
    & $copy @arguments -DryRun 6>$null
    Require ($Calls.Count -eq 0 -and $Rules.Count -eq 0 -and -not (Test-Path "$env:ProgramData/nx-devlink")) 'a dry run changes nothing'
    & $copy @arguments 6>$null
    Require ($Rules['usbipd'].Enabled -eq 'False') 'the rule for the local network is closed'
    Require ($Rules['nx-devlink usbip'].From -eq '100.64.0.1 fd7a:115c:a1e0::1@Tailscale') 'only the PC may connect, only through Tailscale'
    Require ((Get-Policies).Count -eq 2) 'both models are allowed'
    & $copy @arguments 6>$null
    Require ((Get-Policies).Count -eq 2 -and @($Calls | Where-Object { $_ -like 'winget install*' }).Count -eq 1) 'a second run changes nothing'
    & $copy -Undo 6>$null
    Require ($Rules.Count -eq 0 -and (Get-Policies).Count -eq 0 -and -not (Test-Path $program)) 'undo removes everything it made'
    winget install; & $program policy add --effect Allow --operation AutoBind --hardware-id 1111:2222
    & $copy @arguments 6>$null; & $copy -Undo 6>$null
    Require ($Rules['usbipd'].Enabled -eq 'True' -and (Get-Policies).Count -eq 1 -and (Test-Path $program)) 'undo keeps what was there before'
    $global:Stubborn = $true
    Require ((Test-Fails $arguments) -and (Get-Policies).Count -eq 1) 'an open port stops the setup before anything is shared'
    Require (Test-Fails @{ PcAddress = '192.168.0.5'; HardwareId = '057e:3000' }) 'an address outside the VPN is refused'
}
finally { Remove-Item -Recurse -Force $root }
