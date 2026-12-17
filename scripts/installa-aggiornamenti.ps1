<#
.SYNOPSIS
  Crea il collegamento "Aggiorna Nora" sul desktop e, se vuoi, l'aggiornamento automatico.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\installa-aggiornamenti.ps1
  Solo il collegamento sul desktop.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\installa-aggiornamenti.ps1 -Automatico
  Collegamento + Operazione pianificata che ogni 30 minuti controlla GitHub e aggiorna se c'è qualcosa di nuovo.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\installa-aggiornamenti.ps1 -Rimuovi
  Toglie collegamento e Operazione pianificata.
#>
param(
    [switch]$Automatico,
    [int]$OgniMinuti = 30,
    [switch]$Rimuovi
)

$NomeTask = 'VGS - aggiornamento automatico'
$Script = Join-Path $PSScriptRoot 'aggiorna.ps1'
$Collegamento = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Aggiorna Nora.lnk'
$PowerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

if ($Rimuovi) {
    if (Test-Path $Collegamento) { Remove-Item $Collegamento; Write-Host 'Collegamento tolto.' }
    if (Get-ScheduledTask -TaskName $NomeTask -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $NomeTask -Confirm:$false
        Write-Host 'Aggiornamento automatico tolto.'
    }
    exit 0
}

# Collegamento sul desktop
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($Collegamento)
$lnk.TargetPath = $PowerShell
$lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`""
$lnk.WorkingDirectory = Split-Path -Parent $PSScriptRoot
$lnk.IconLocation = "$env:SystemRoot\System32\shell32.dll,238"
$lnk.Description = 'Scarica le novità di Virtual Girlfriend Studio e riavvia tutto'
$lnk.Save()
Write-Host "Creato il collegamento: $Collegamento" -ForegroundColor Green

if ($Automatico) {
    $azione = New-ScheduledTaskAction -Execute $PowerShell `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Script`" -SoloSeCiSonoNovita -SenzaBrowser -SenzaPausa" `
        -WorkingDirectory (Split-Path -Parent $PSScriptRoot)
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) `
        -RepetitionInterval (New-TimeSpan -Minutes $OgniMinuti)
    # Anche all'accesso a Windows: avvia Docker, che riaccende da solo Nora e il tunnel per il telefono.
    $accesso = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $impostazioni = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    # Gira come il tuo utente, solo quando sei collegato: usa il tuo login GitHub e il tuo Docker Desktop.
    $principale = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $NomeTask -Action $azione -Trigger @($trigger, $accesso) -Settings $impostazioni `
        -Principal $principale -Description 'Controlla GitHub e aggiorna Virtual Girlfriend Studio se ci sono novità' -Force | Out-Null
    Write-Host "Attivato l'aggiornamento automatico: ogni $OgniMinuti minuti controlla GitHub." -ForegroundColor Green
    Write-Host 'Il registro è in logs\aggiorna.log. Per toglierlo: rilancia questo script con -Rimuovi.'
}
