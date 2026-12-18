<#
.SYNOPSIS
  Aggiorna Virtual Girlfriend Studio all'ultima versione e lo riavvia.

.DESCRIPTION
  1. Avvia Docker Desktop se è spento.
  2. Scarica le novità da GitHub (git pull, solo avanti veloce: non tocca le tue modifiche).
  3. Ricostruisce e riavvia i container (docker compose up -d --build); se le librerie web
     sono cambiate riavvia anche il container web, che le reinstalla.
  4. Aspetta che API e pagina web rispondano.
  5. Apre il browser.
  Tutto finisce anche in logs\aggiorna.log.

.PARAMETER SoloSeCiSonoNovita
  Se su GitHub non c'è niente di nuovo, esce subito senza toccare niente (usato dall'aggiornamento automatico).

.PARAMETER SenzaBrowser
  Non apre il browser alla fine.

.PARAMETER SenzaPausa
  In caso di errore non aspetta Invio prima di chiudere la finestra.
#>
param(
    [switch]$SoloSeCiSonoNovita,
    [switch]$SenzaBrowser,
    [switch]$SenzaPausa
)

$Radice = Split-Path -Parent $PSScriptRoot
Set-Location $Radice
$CartellaLog = Join-Path $Radice 'logs'
New-Item -ItemType Directory -Force -Path $CartellaLog | Out-Null
$FileLog = Join-Path $CartellaLog 'aggiorna.log'

function Scrivi([string]$Testo, [string]$Colore = 'Gray') {
    $riga = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $Testo
    Add-Content -Path $FileLog -Value $riga -Encoding UTF8
    Write-Host $Testo -ForegroundColor $Colore
}

function Esegui([string]$Comando, [string[]]$Argomenti) {
    # Mostra e registra l'output di un comando esterno; restituisce il codice di uscita.
    & $Comando @Argomenti 2>&1 | ForEach-Object {
        $t = "$_"
        Add-Content -Path $FileLog -Value "    $t" -Encoding UTF8
        Write-Host "    $t" -ForegroundColor DarkGray
    }
    return $LASTEXITCODE
}

function Fine([int]$Codice) {
    # La finestra resta aperta solo se qualcosa è andato storto, così leggi l'errore.
    if ($Codice -ne 0 -and -not $SenzaPausa -and -not $SoloSeCiSonoNovita) {
        Write-Host ''
        Read-Host 'Premi Invio per chiudere'
    }
    exit $Codice
}

function LeggiPorta([string]$Nome, [int]$Predefinita) {
    $envFile = Join-Path $Radice '.env'
    if (Test-Path $envFile) {
        $riga = Get-Content $envFile | Where-Object { $_ -match "^\s*$Nome\s*=\s*(\d+)" } | Select-Object -Last 1
        if ($riga -match "=\s*(\d+)") { return [int]$Matches[1] }
    }
    return $Predefinita
}

function Aspetta([string]$Url, [int]$Secondi) {
    $limite = (Get-Date).AddSeconds($Secondi)
    while ((Get-Date) -lt $limite) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
            if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { return $true }
        } catch { }
        Start-Sleep -Seconds 3
    }
    return $false
}

Scrivi '=== Aggiornamento Virtual Girlfriend Studio ===' 'Cyan'

# --- 1. Docker -----------------------------------------------------------------
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    $dockerDesktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
    if (-not (Test-Path $dockerDesktop)) {
        Scrivi 'Docker non risponde e non trovo Docker Desktop. Avvialo a mano e riprova.' 'Red'
        Fine 1
    }
    Scrivi 'Docker è spento: avvio Docker Desktop...' 'Yellow'
    Start-Process $dockerDesktop
    $limite = (Get-Date).AddMinutes(3)
    do {
        Start-Sleep -Seconds 5
        docker info *> $null
    } while ($LASTEXITCODE -ne 0 -and (Get-Date) -lt $limite)
    if ($LASTEXITCODE -ne 0) {
        Scrivi 'Docker Desktop non è partito entro 3 minuti.' 'Red'
        Fine 1
    }
}

# --- 2. Codice da GitHub ---------------------------------------------------------
$ramo = (git rev-parse --abbrev-ref HEAD).Trim()
if ($ramo -ne 'main') {
    Scrivi "Sei sul ramo '$ramo', non su main: non aggiorno il codice. (git switch main per tornarci)" 'Yellow'
    if ($SoloSeCiSonoNovita) { exit 0 }
} else {
    if ((Esegui git @('fetch', '--quiet', 'origin', 'main')) -ne 0) {
        Scrivi 'Non riesco a contattare GitHub (rete o login). Riprova più tardi.' 'Red'
        Fine 1
    }
    $locale = (git rev-parse HEAD).Trim()
    $remoto = (git rev-parse origin/main).Trim()
    if ($locale -eq $remoto) {
        Scrivi 'Il codice è già all''ultima versione.' 'Green'
        if ($SoloSeCiSonoNovita) { exit 0 }
    } else {
        $modificati = git status --porcelain --untracked-files=no
        if ($modificati) {
            Scrivi 'Hai file modificati a mano nel progetto: non li sovrascrivo.' 'Red'
            $modificati | ForEach-Object { Scrivi "    $_" 'Red' }
            Scrivi 'Per scartarli: git restore .   (poi rilancia l''aggiornamento)' 'Yellow'
            Fine 1
        }
        Scrivi 'Novità trovate:' 'Cyan'
        Esegui git @('log', '--oneline', "$locale..$remoto") | Out-Null
        if ((Esegui git @('pull', '--ff-only', '--quiet', 'origin', 'main')) -ne 0) {
            Scrivi 'git pull non riuscito (vedi sopra).' 'Red'
            Fine 1
        }
    }
}

# --- 3. Container ----------------------------------------------------------------
Scrivi 'Ricostruisco e riavvio i container (la prima volta ci vuole qualche minuto)...' 'Cyan'
if ((Esegui docker @('compose', 'up', '-d', '--build', '--remove-orphans')) -ne 0) {
    Scrivi 'docker compose non riuscito (vedi sopra o logs\aggiorna.log).' 'Red'
    Fine 1
}

# Il container web installa le librerie (npm ci) solo quando parte: se package-lock.json è cambiato
# va riavviato, altrimenti la pagina cerca librerie nuove che non ha (es. "Failed to resolve import").
$lock = Join-Path $Radice 'apps\web\package-lock.json'
$timbro = Join-Path $CartellaLog 'web-dipendenze.hash'
$hashLock = (Get-FileHash $lock -Algorithm SHA256).Hash
$hashPrima = if (Test-Path $timbro) { (Get-Content $timbro -Raw).Trim() } else { '' }
if ($hashLock -ne $hashPrima) {
    Scrivi 'Librerie della pagina web cambiate: riavvio il container web per installarle...' 'Cyan'
    if ((Esegui docker @('compose', 'restart', 'web')) -ne 0) {
        Scrivi 'Riavvio del container web non riuscito (vedi sopra).' 'Red'
        Fine 1
    }
    Set-Content -Path $timbro -Value $hashLock -Encoding ASCII
}

# --- 4. Attesa -------------------------------------------------------------------
$portaApi = LeggiPorta 'VGS_API_PORT' 18000
$portaWeb = LeggiPorta 'VGS_WEB_PORT' 5173
Scrivi "Aspetto che l'API risponda (porta $portaApi)..."
if (-not (Aspetta "http://localhost:$portaApi/api/health" 300)) {
    Scrivi "L'API non risponde dopo 5 minuti. Controlla: docker compose logs api" 'Red'
    Fine 1
}
Scrivi "Aspetto la pagina web (porta $portaWeb)..."
if (-not (Aspetta "http://localhost:$portaWeb/" 300)) {
    Scrivi 'La pagina web non risponde dopo 5 minuti. Controlla: docker compose logs web' 'Red'
    Fine 1
}

# Accesso dal telefono: se il collegamento non va avvisa, ma l'app sul PC funziona lo stesso.
# Si chiede al container: in versione privata l'indirizzo non si apre da Windows, se non ha Tailscale.
if ((docker compose config --services 2>$null) -contains 'tunnel') {
    Scrivi 'Controllo il collegamento per il telefono...'
    $limite = (Get-Date).AddSeconds(60)
    $nome = ''
    do {
        try {
            $stato = (docker compose exec -T tunnel tailscale status --json 2>$null) -join "`n" | ConvertFrom-Json
            if ($stato.BackendState -eq 'Running') { $nome = $stato.Self.DNSName.TrimEnd('.') }
        } catch { }
        if (-not $nome) { Start-Sleep -Seconds 3 }
    } while (-not $nome -and (Get-Date) -lt $limite)
    docker compose exec -T tunnel wget -q -T 5 -O /dev/null http://web-public:8080/ *> $null
    if ($nome -and $LASTEXITCODE -eq 0) {
        Scrivi "Pronta anche per il telefono: https://$nome" 'Green'
    } else {
        Scrivi 'Il telefono per ora non la raggiunge. Controlla: docker compose logs tunnel' 'Yellow'
    }
}

$versione = (git log -1 --format='%h %s').Trim()
Scrivi "Fatto. Versione in uso: $versione" 'Green'

# --- 5. Browser ------------------------------------------------------------------
if (-not $SenzaBrowser) { Start-Process "http://localhost:$portaWeb" }
Fine 0
