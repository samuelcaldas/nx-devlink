<#
Purpose: share the console and the test phone of this Windows computer with ONE Linux PC, through Tailscale only.
Steps:   1. installs usbipd-win (winget) when it is missing; 2. closes the installer's firewall rule (local network) and opens TCP 3240 only
         for the PC, on the Tailscale interface; 3. checks that; 4. allows the given USB models to be taken by the PC (AutoBind policy).
         With -Ssh it also opens an SSH server for the PC with one key that can only tunnel connections (no commands, no files). Off by default.
Usage:   powershell -ExecutionPolicy Bypass -File laptop_setup.ps1 -PcAddress 100.x.y.z -HardwareId 057e:3000,04e8:6860 [-DryRun]
         powershell -ExecutionPolicy Bypass -File laptop_setup.ps1 -Undo [-DryRun]
         On the PC, `scripts/remote_usb/remote_usb.py setup-command` prints the first line with the right addresses.
Args:    -PcAddress  Tailscale addresses of the PC, comma separated   -HardwareId  VID:PID list   -Ssh "ssh-ed25519 AAAA... name"
         -Interface  network interface of another VPN or a test network; then any address is accepted (default: Tailscale)
         -DryRun     prints each change and makes none                -Undo        takes back only what this script did
Output:  %ProgramData%\nx-devlink\remote-usb.json (what was changed, for -Undo) and remote-usb.log
Needs:   Windows 10/11, administrator rights (it asks for them), Tailscale connected.
#>
[CmdletBinding()]
param(
    [string]$PcAddress = '',
    [string]$HardwareId = '057e:3000,04e8:6860',
    [string]$Ssh = '',
    [string]$Interface = '',
    [switch]$Undo,
    [switch]$DryRun
)
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$Folder = Join-Path $env:ProgramData 'nx-devlink'
$JournalPath = Join-Path $Folder 'remote-usb.json'
$LogPath = Join-Path $Folder 'remote-usb.log'
$UsbRule = 'nx-devlink usbip'
$SshRule = 'nx-devlink ssh'
$MinimumVersion = [version]'5.0'
$Package = 'https://github.com/dorssel/usbipd-win/releases/download/v5.3.0/usbipd-win_5.3.0_x64.msi' # without winget
$KeyLimits = 'restrict,port-forwarding,command="exit"' # `restrict` alone still allows commands
$Guid = '[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}'

function Say([string]$Text) {
    Write-Host $Text
    if (-not $DryRun) { Add-Content -Path $LogPath -Value ('{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $Text) }
}

function Change([string]$Text, [scriptblock]$Action) {
    if ($DryRun) { Write-Host "WOULD: $Text"; return }
    Say "DO: $Text"
    & $Action
}

function Test-Administrator {
    $principal = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
    $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Restart-AsAdministrator {
    $list = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
    if ($Undo) { $list += '-Undo' }
    if ($PcAddress) { $list += @('-PcAddress', $PcAddress, '-HardwareId', $HardwareId) }
    if ($Ssh) { $list += @('-Ssh', "`"$Ssh`"") }
    if ($Interface) { $list += @('-Interface', "`"$Interface`"") }
    Start-Process powershell -Verb RunAs -ArgumentList $list
}

function Read-Journal {
    $journal = @{ usbipdInstalled = $false; closedRules = @(); policies = @(); sshInstalled = $false; sshKey = '' }
    if (-not (Test-Path $JournalPath)) { return $journal }
    $saved = Get-Content $JournalPath -Raw | ConvertFrom-Json
    foreach ($name in @($journal.Keys)) { if ($saved.PSObject.Properties[$name]) { $journal[$name] = $saved.$name } }
    $journal
}

function Save-Journal($Journal) {
    if (-not $DryRun) { $Journal | ConvertTo-Json | Set-Content -Path $JournalPath -Encoding UTF8 }
}

function Assert-Input {
    foreach ($address in $PcAddress.Split(',')) {
        $parsed = $null
        if (-not [Net.IPAddress]::TryParse($address, [ref]$parsed)) { throw "Bad address: '$address'. Use -PcAddress with the VPN address of the PC." }
        if (-not $Interface -and $address -notmatch '^(100\.|fd7a:115c:a1e0:)') { throw "$address is not a Tailscale address." }
    }
    foreach ($id in $HardwareId.Split(',')) { if ($id -notmatch '^[0-9a-fA-F]{4}:[0-9a-fA-F]{4}$') { throw "Bad USB id: '$id'" } }
    if ($Ssh -and $Ssh -notmatch '^ssh-ed25519 [A-Za-z0-9+/=]+( [\w.@-]+)?$') { throw 'The SSH key must be one ssh-ed25519 public key.' }
}

function Get-VpnInterface {
    if ($Interface) { return (Get-NetAdapter -Name $Interface).Name }
    $adapter = Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceDescription -like '*Tailscale*' -and $_.Status -eq 'Up' }
    if (-not $adapter) { throw 'Tailscale is not connected on this computer.' }
    @($adapter)[0].Name
}

function Get-Usbipd {
    $program = Join-Path $env:ProgramFiles 'usbipd-win\usbipd.exe'
    if (Test-Path $program) { $program }
}

function Install-FromPackage {
    $file = Join-Path $env:TEMP 'usbipd-win.msi'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest $Package -OutFile $file -UseBasicParsing
    $signature = Get-AuthenticodeSignature $file
    if ($signature.Status -ne 'Valid') { throw "The package has no valid signature ($($signature.Status))." }
    Say "package signed by $($signature.SignerCertificate.Subject)"
    $code = (Start-Process msiexec -ArgumentList '/i', "`"$file`"", '/qn', '/norestart' -Wait -PassThru).ExitCode
    if ($code -notin 0, 3010) { throw "The installer ended with code $code." }
}

function Uninstall-Usbipd([string]$Program) {
    & $Program unbind --all
    if (Get-Command winget -ErrorAction SilentlyContinue) { winget uninstall --exact --id dorssel.usbipd-win | Out-Host; return }
    $entry = Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' |
        Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -like 'usbipd-win*' -and $_.PSChildName -like '{*}' }
    Start-Process msiexec -ArgumentList '/x', @($entry)[0].PSChildName, '/qn', '/norestart' -Wait
}

function Install-Usbipd($Journal) {
    if (Get-Usbipd) { return }
    $Journal.usbipdInstalled = $true
    Save-Journal $Journal
    Change 'install usbipd-win' {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            winget install --exact --id dorssel.usbipd-win --accept-source-agreements --accept-package-agreements | Out-Host
        } else { Install-FromPackage }
        if (-not (Get-Usbipd)) { throw 'usbipd-win was not installed. Restart Windows and run this again.' }
    }
}

function Assert-UsbipdVersion {
    $program = Get-Usbipd
    if (-not $program) { return }
    $found = [version]([regex]::Match((& $program --version | Out-String), '\d+\.\d+(\.\d+)?').Value)
    if ($found -lt $MinimumVersion) { throw "usbipd-win $found is too old. Run: winget upgrade dorssel.usbipd-win" }
    Say "usbipd-win $found"
}

# Every enabled inbound rule that lets somebody reach this port, except our own.
function Get-OpenRule([int]$Port, [string]$OwnRule, [string]$Program) {
    Get-NetFirewallPortFilter -Protocol TCP -ErrorAction SilentlyContinue | Where-Object { @($_.LocalPort) -contains "$Port" } |
        Get-NetFirewallRule | Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' -and $_.DisplayName -ne $OwnRule }
    if (-not $Program) { return }
    Get-NetFirewallApplicationFilter -Program $Program -ErrorAction SilentlyContinue |
        Get-NetFirewallRule | Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' -and $_.DisplayName -ne $OwnRule }
}

function Set-PortForPc($Journal, [int]$Port, [string]$Rule, [string]$Program, [string]$Adapter) {
    foreach ($open in @(Get-OpenRule $Port $Rule $Program | Sort-Object Name -Unique)) {
        $Journal.closedRules = @($Journal.closedRules) + $open.Name | Sort-Object -Unique
        Save-Journal $Journal
        Change "close the firewall rule '$($open.DisplayName)'" { Disable-NetFirewallRule -Name $open.Name }
    }
    Change "open TCP $Port on '$Adapter' only for $PcAddress" {
        Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
            -RemoteAddress $PcAddress.Split(',') -InterfaceAlias $Adapter -Profile Any | Out-Null
    }
    if (-not $DryRun -and @(Get-OpenRule $Port $Rule $Program).Count -gt 0) { throw "TCP $Port is still open for others. Nothing is shared." }
    $loose = @(Get-NetFirewallProfile | Where-Object { $_.Enabled -ne 'True' })
    if ($loose.Count -gt 0) { throw "Windows Firewall is off ($($loose.Name -join ', ')). Turn it on first. Nothing is shared." }
}

function Get-PolicyId([string]$Program) { @([regex]::Matches((& $Program policy list | Out-String), $Guid) | ForEach-Object { $_.Value }) }

function Add-Policy($Journal) {
    $program = Get-Usbipd
    foreach ($id in $HardwareId.ToLower().Split(',')) {
        if ($program -and (& $program policy list | Out-String).ToLower().Contains($id)) { Say "already allowed: $id"; continue }
        Change "allow the PC to take USB devices of the model $id" {
            $before = Get-PolicyId $program
            & $program policy add --effect Allow --operation AutoBind --hardware-id $id
            if ($LASTEXITCODE -ne 0) { throw "usbipd refused the policy for $id" }
            $Journal.policies = @($Journal.policies) + @(Get-PolicyId $program | Where-Object { $before -notcontains $_ })
            Save-Journal $Journal
        }
    }
}

function Add-Ssh($Journal, [string]$Adapter) {
    $keys = Join-Path $env:ProgramData 'ssh\administrators_authorized_keys'
    if (Get-Service sshd -ErrorAction SilentlyContinue) { throw 'An SSH server is here already. Add the key to it by hand; this script does not change it.' }
    $Journal.sshInstalled = $true
    $Journal.sshKey = "$KeyLimits $Ssh"
    Save-Journal $Journal
    Change 'install the OpenSSH server of Windows, stopped' {
        Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
        Stop-Service sshd -ErrorAction SilentlyContinue
    }
    Set-PortForPc $Journal 22 $SshRule '' $Adapter
    Change 'allow only this key, no passwords, then start the server' {
        Start-Service sshd; Stop-Service sshd # the first start writes the settings and the host keys
        $settings = Join-Path $env:ProgramData 'ssh\sshd_config'
        @('PasswordAuthentication no', 'KbdInteractiveAuthentication no') + (Get-Content $settings) | Set-Content $settings
        Add-Content -Path $keys -Value $Journal.sshKey
        icacls $keys /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null
        Set-Service sshd -StartupType Automatic
        Start-Service sshd
    }
}

function Undo-Everything {
    $journal = Read-Journal
    $program = Get-Usbipd
    foreach ($policy in @($journal.policies | Where-Object { $_ })) {
        Change "remove the USB policy $policy" { & $program policy remove --guid $policy }
    }
    if ($journal.usbipdInstalled -and $program) {
        Change 'stop sharing and uninstall usbipd-win' { Uninstall-Usbipd $program }
    }
    if ($journal.sshInstalled) {
        Change 'remove the SSH server and its key' {
            Stop-Service sshd -ErrorAction SilentlyContinue
            $keys = Join-Path $env:ProgramData 'ssh\administrators_authorized_keys'
            if (Test-Path $keys) { @(Get-Content $keys | Where-Object { $_ -ne $journal.sshKey }) | Set-Content $keys }
            Remove-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
        }
    }
    foreach ($rule in @($UsbRule, $SshRule)) {
        Change "remove the firewall rule '$rule'" { Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule }
    }
    foreach ($name in @($journal.closedRules | Where-Object { $_ })) {
        Change "open the earlier firewall rule $name again" { Enable-NetFirewallRule -Name $name -ErrorAction SilentlyContinue }
    }
    Change 'forget the journal' { Remove-Item $JournalPath -ErrorAction SilentlyContinue }
}

function Install-Everything {
    Assert-Input
    $adapter = Get-VpnInterface
    $journal = Read-Journal
    Install-Usbipd $journal
    Assert-UsbipdVersion
    Set-PortForPc $journal 3240 $UsbRule (Get-Usbipd) $adapter
    Add-Policy $journal
    if ($Ssh) { Add-Ssh $journal $adapter }
    if ($DryRun) { return }
    & (Get-Usbipd) list
    Say "READY. Tell the PC the name of this computer: $env:COMPUTERNAME (user: $env:USERNAME)"
}

if (-not $DryRun -and -not (Test-Administrator)) { Restart-AsAdministrator; return }
if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $Folder | Out-Null }
if ($Undo) { Undo-Everything; return }
Install-Everything
