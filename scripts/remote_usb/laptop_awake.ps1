<#
Purpose: keep the Windows computer awake while the PC uses its devices. Changes no setting: the request ends with this process.
Usage:   from the PC: scp it once, then `ssh LAPTOP powershell -NoProfile -ExecutionPolicy Bypass -File laptop_awake.ps1` (as a user service)
Output:  "awake request active", then nothing. Check with `powercfg /requests`. Limit: closing the lid or an empty battery still ends the session.
#>
$ErrorActionPreference = 'Stop'
Add-Type -Name Power -Namespace NxDevlink -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$SystemRequired = [uint32]2147483649 # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
if ([NxDevlink.Power]::SetThreadExecutionState($SystemRequired) -eq 0) { throw 'Windows refused the request.' }
Write-Output 'awake request active'
while ($true) { Write-Output '.'; Start-Sleep 60 } # the write ends the script when the connection is gone
