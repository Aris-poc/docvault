# DocVault - installation sur Windows 10/11 (64 bits), sans droits administrateur.
#
# Tout est installé DANS le dossier du projet (runtime\, .venv\, models\, data\) :
#   - uv (gestionnaire Python autonome) et Python 3.12 ;
#   - les bibliothèques Python ;
#   - llama.cpp (moteur d'IA) : version CUDA si GPU NVIDIA, Vulkan si GPU AMD/Intel, sinon CPU ;
#   - les modèles d'IA adaptés au matériel détecté.
# Connexion Internet nécessaire PENDANT l'installation uniquement. Ensuite, DocVault fonctionne hors ligne.
#
#   - LibreOffice (conversions Word/Excel/PowerPoint/HTML -> PDF), extrait sans installation ;
#     ignoré si le poste manque de mémoire (< 8 Go) ou d'espace disque (< 3 Go restants), ce qui est signalé ;
#   - les modèles OCR (lecture des PDF scannés).
# Usage : setup.cmd [-Profil auto|leger|equilibre|qualite] [-NoStart] [-LlamaTag b1234] [-Backend auto|cuda|vulkan|cpu] [-SansOffice] [-AvecOffice]

param(
    [ValidateSet("auto", "leger", "equilibre", "qualite")][string]$Profil = "auto",
    [ValidateSet("auto", "cuda", "vulkan", "cpu")][string]$Backend = "auto",
    [string]$LlamaTag = "latest",
    [switch]$SansOffice,
    [switch]$AvecOffice,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest est très lent avec la barre de progression
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Rt = Join-Path $Root "runtime"
$Models = Join-Path $Root "models"
$Data = Join-Path $Root "data"
foreach ($d in @($Rt, $Models, $Data)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
$Log = Join-Path $Data "setup.log"
Start-Transcript -Path $Log -Append | Out-Null
Write-Host ("Installation lancée le {0}" -f (Get-Date).ToString("dd/MM/yyyy à HH:mm:ss"))

# Horodatage : chaque ligne porte l'heure, chaque étape sa durée, et un récapitulatif termine le journal.
$script:T0 = Get-Date
$script:Steps = New-Object System.Collections.ArrayList
function Now { (Get-Date).ToString("HH:mm:ss") }
function Fmt-Duree([TimeSpan]$d) {
    if ($d.TotalSeconds -lt 60) { return ("{0:N0} s" -f [math]::Floor($d.TotalSeconds)) }
    return ("{0} min {1:D2} s" -f [math]::Floor($d.TotalMinutes), $d.Seconds)
}
function End-Step([string]$etat = "terminée") {
    if ($script:Steps.Count -gt 0) {
        $last = $script:Steps[$script:Steps.Count - 1]
        if (-not $last.Fin) {
            $last.Fin = Get-Date
            Write-Host ("[{0}]     Étape {1} {2} après {3}" -f (Now), $last.N, $etat, (Fmt-Duree ($last.Fin - $last.Debut))) -ForegroundColor DarkGray
        }
    }
}
function Step([string]$n, [string]$msg) {
    End-Step
    [void]$script:Steps.Add([pscustomobject]@{ N = $n; Nom = $msg; Debut = (Get-Date); Fin = $null })
    Write-Host ""; Write-Host "[$(Now)] [$n] $msg" -ForegroundColor Cyan
}
function Recap([string]$etat = "terminée") {
    End-Step $etat
    Write-Host ""
    Write-Host "Récapitulatif (début, durée, étape) :"
    foreach ($s in $script:Steps) {
        $fin = if ($s.Fin) { $s.Fin } else { Get-Date }
        Write-Host ("    {0}  [{1}]  {2,-11} {3}" -f $s.Debut.ToString("HH:mm:ss"), $s.N, (Fmt-Duree ($fin - $s.Debut)), $s.Nom)
    }
    Write-Host ("    Durée totale : {0} (de {1} à {2})" -f (Fmt-Duree ((Get-Date) - $script:T0)), $script:T0.ToString("HH:mm:ss"), (Now))
}
function Info([string]$msg) { Write-Host "[$(Now)]     $msg" }
function Warn([string]$msg) { Write-Host "[$(Now)]     ATTENTION : $msg" -ForegroundColor Yellow }
function Fail([string]$msg) {
    Write-Host ""; Write-Host "[$(Now)] ERREUR : $msg" -ForegroundColor Red
    Recap "interrompue"
    Write-Host "Journal complet : $Log"
    Stop-Transcript | Out-Null
    exit 1
}

function Run-Native([scriptblock]$cmd) {
    # Windows PowerShell 5.1 transforme la sortie d'erreur d'un programme en erreur bloquante
    # quand $ErrorActionPreference vaut "Stop" : on l'assouplit le temps de l'appel.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { $out = & $cmd 2>&1 | Out-String } finally { $ErrorActionPreference = $prev }
    return $out
}

function Download([string]$url, [string]$dest) {
    # curl.exe est fourni avec Windows 10 (1803+) et 11 : reprise de téléchargement et barre de progression.
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    if (Test-Path $curl) {
        $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
        & $curl -L --fail --retry 3 --retry-delay 3 -C - -o $dest $url
        $code = $LASTEXITCODE; $ErrorActionPreference = $prev
        if ($code -ne 0) { throw "Téléchargement impossible : $url" }
    } else {
        Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing
    }
}

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "  Installation de DocVault (IA documentaire 100 % locale)" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Info "Dossier : $Root"

# ------------------------------------------------------------------ 1. Contrôles
Step "1/8" "Vérification du poste"
if (-not [Environment]::Is64BitOperatingSystem) { Fail "Windows 64 bits requis." }
$drive = (Get-Item $Root).PSDrive
$freeGo = [math]::Round($drive.Free / 1GB, 1)
Info "Espace libre sur $($drive.Name): : $freeGo Go"
if ($freeGo -lt 10) { Fail "Au moins 10 Go d'espace libre sont nécessaires (modèles d'IA). LibreOffice, facultatif, demande environ 3 Go de plus." }
$ramGo = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Info "Mémoire vive : $ramGo Go"
if ($ramGo -lt 7.5) { Warn "Moins de 8 Go de RAM : DocVault sera lent." }

# Carte graphique
$gpuName = ""; $vramMo = 0; $gpuVendor = "aucun"
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) {
    $cand = Join-Path $env:SystemRoot "System32\nvidia-smi.exe"
    if (Test-Path $cand) { $smi = Get-Item $cand }
}
if ($smi) {
    try {
        $smiPath = $smi.Source
        $line = (Run-Native { & $smiPath --query-gpu=name,memory.total --format=csv,noheader,nounits }).Trim().Split("`n")[0]
        if ($line) {
            $parts = $line.Split(",")
            $gpuName = $parts[0].Trim(); $vramMo = [int]$parts[1].Trim(); $gpuVendor = "nvidia"
        }
    } catch { }
}
if ($gpuVendor -eq "aucun") {
    $vc = Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match "AMD|Radeon|Intel.*Arc|NVIDIA" } | Select-Object -First 1
    if ($vc) { $gpuName = $vc.Name; $gpuVendor = "autre" }
}
if ($gpuName) { Info "Carte graphique : $gpuName $(if ($vramMo) { "($vramMo Mo)" })" } else { Info "Aucune carte graphique compatible détectée : calcul sur le processeur." }

# ------------------------------------------------------------------ 2. Python
Step "2/8" "Python et bibliothèques (installés dans le dossier du projet)"
$uvDir = Join-Path $Rt "uv"
$uv = Join-Path $uvDir "uv.exe"
if (-not (Test-Path $uv)) {
    Info "Téléchargement de uv…"
    $zip = Join-Path $Rt "uv.zip"
    Download "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip" $zip
    Expand-Archive -Path $zip -DestinationPath $uvDir -Force
    Remove-Item $zip
    $found = Get-ChildItem -Path $uvDir -Recurse -Filter uv.exe | Select-Object -First 1
    if ($found -and $found.FullName -ne $uv) { Move-Item $found.FullName $uv -Force }
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $Rt "python"
$env:UV_CACHE_DIR = Join-Path $Rt "uv-cache"
$env:UV_PROJECT_ENVIRONMENT = Join-Path $Root ".venv"
$env:UV_PYTHON_PREFERENCE = "only-managed"
Push-Location $Root
$prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
& $uv sync --frozen --no-dev --python 3.12
$code = $LASTEXITCODE; $ErrorActionPreference = $prev
Pop-Location
if ($code -ne 0) { Fail "Installation des bibliothèques Python impossible." }
Info "Python prêt."

# ------------------------------------------------------------------ 3. Profil
Step "3/8" "Choix du modèle"
$cfgModels = Get-Content (Join-Path $PSScriptRoot "models.json") -Raw -Encoding UTF8 | ConvertFrom-Json
if ($Profil -eq "auto") {
    if ($gpuVendor -eq "nvidia" -and $vramMo -ge 10000) { $Profil = "qualite" }
    elseif ($gpuVendor -eq "nvidia" -and $vramMo -ge 6000) { $Profil = "equilibre" }
    else { $Profil = "leger" }
}
$p = $cfgModels.profils.$Profil
Info "Profil : $Profil ($($p.description)) -> $($p.nom)"

# ------------------------------------------------------------------ 4. llama.cpp
Step "4/8" "Moteur d'IA llama.cpp"
if ($Backend -eq "auto") {
    if ($gpuVendor -eq "nvidia") { $Backend = "cuda" } elseif ($gpuVendor -eq "autre") { $Backend = "vulkan" } else { $Backend = "cpu" }
}
$order = @($Backend)
if ($Backend -eq "cuda") { $order += @("vulkan", "cpu") } elseif ($Backend -eq "vulkan") { $order += @("cpu") }

# La « dernière version » officielle de llama.cpp ne contient pas toujours les binaires (ex. v1.2.0 :
# seulement nightly-tag.txt). Les archives Windows sont sur les versions numérotées « bNNNNN ».
# On parcourt donc les versions récentes et on prend la première qui fournit l'archive voulue.
$releases = @()
try {
    $url = if ($LlamaTag -eq "latest") { "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=40" } else { "https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/$LlamaTag" }
    $raw = Invoke-RestMethod -Uri $url -Headers @{ "User-Agent" = "DocVault-setup" }
    # PowerShell 5.1 renvoie un tableau JSON comme un seul objet : on l'énumère explicitement.
    $releases = @($raw | ForEach-Object { $_ })
} catch { Warn "Impossible de lire la liste des versions de llama.cpp sur GitHub : $($_.Exception.Message)" }
$releases = @($releases | Where-Object { -not $_.draft })

function Find-Server([string]$dir) {
    $e = Get-ChildItem -Path $dir -Recurse -Filter llama-server.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($e) { return @{ path = $e.FullName; dir = $e.DirectoryName; sub = @() } }
    $e = Get-ChildItem -Path $dir -Recurse -Filter llama.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($e) { return @{ path = $e.FullName; dir = $e.DirectoryName; sub = @("serve") } }
    return $null
}

function Find-Asset([string]$backend) {
    $pattern = switch ($backend) {
        "cuda"   { '^llama-.*-bin-win-cuda-12[\.\d]*-x64\.zip$' }
        "vulkan" { '^llama-.*-bin-win-vulkan-x64\.zip$' }
        default  { '^llama-.*-bin-win-cpu-x64\.zip$' }
    }
    foreach ($r in $releases) {
        $a = $r.assets | Where-Object { $_.name -match $pattern } | Sort-Object name -Descending | Select-Object -First 1
        if ($a) { return @{ release = $r; asset = $a } }
    }
    return $null
}

$llamaExe = $null
$usedBackend = $null
foreach ($b in $order) {
    $dir = Join-Path $Rt "llama\$b"
    $exe = Find-Server $dir
    # Installation CUDA incomplète (bibliothèques cudart absentes, ex. installation interrompue) : on recommence.
    if ($exe -and $b -eq "cuda" -and -not (Test-Path (Join-Path $exe.dir "cudart64_*.dll"))) {
        Warn "Installation CUDA incomplète détectée : nouveau téléchargement."
        Remove-Item -Path $dir -Recurse -Force
        $exe = $null
    }
    if (-not $exe) {
        $found = Find-Asset $b
        if (-not $found) { Warn "Aucune archive llama.cpp '$b' trouvée dans les versions récentes."; continue }
        $release = $found.release; $asset = $found.asset
        Info "Version llama.cpp retenue : $($release.tag_name)"
        Info "Téléchargement de $($asset.name)…"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $zip = Join-Path $Rt $asset.name
        Download $asset.browser_download_url $zip
        Expand-Archive -Path $zip -DestinationPath $dir -Force
        Remove-Item $zip
        if ($b -eq "cuda") {
            $cudaVer = [regex]::Match($asset.name, 'cuda-(12[\.\d]*)-x64').Groups[1].Value
            # Attention : PowerShell ignore la casse des variables ($cudart et non $rt, qui écraserait $Rt)
            $cudart = $release.assets | Where-Object { $_.name -match "^cudart-.*win-cuda-$([regex]::Escape($cudaVer))-x64\.zip$" } | Select-Object -First 1
            if ($cudart) {
                Info "Téléchargement des bibliothèques CUDA ($($cudart.name))…"
                $zip = Join-Path $Rt $cudart.name
                Download $cudart.browser_download_url $zip
                $exeDir = (Find-Server $dir).dir
                Expand-Archive -Path $zip -DestinationPath $exeDir -Force
                Remove-Item $zip
            }
        }
        $exe = Find-Server $dir
    }
    if (-not $exe) { continue }
    # Test de fonctionnement : le binaire doit démarrer et, en CUDA/Vulkan, voir la carte graphique.
    $exePath = $exe.path; $exeSub = $exe.sub
    $out = Run-Native { & $exePath @exeSub --list-devices }
    if (-not $out) { Warn "llama-server ($b) ne démarre pas."; continue }
    if ($b -eq "cuda" -and $out -notmatch "CUDA") { Warn "CUDA indisponible (pilote NVIDIA trop ancien ?). Essai suivant."; continue }
    if ($b -eq "vulkan" -and $out -notmatch "Vulkan") { Warn "Vulkan indisponible. Essai suivant."; continue }
    $llamaExe = $exe.path; $llamaSub = $exe.sub; $usedBackend = $b
    break
}
if (-not $llamaExe) { Fail "Le moteur llama.cpp n'a pas pu être installé." }
Info "Moteur : $usedBackend ($llamaExe)"
if ($usedBackend -eq "cpu" -and $gpuVendor -ne "aucun") { Warn "Le GPU n'est pas utilisé : réponses plus lentes. Mettez à jour le pilote graphique puis relancez setup." }

# ------------------------------------------------------------------ 5. Modèles
Step "5/8" "Modèles d'IA (une seule fois ; reprise possible si interrompu)"
function Get-Model($m) {
    $dest = Join-Path $Models $m.fichier
    $expected = $null
    try {
        $tree = Invoke-RestMethod -Uri "https://huggingface.co/api/models/$($m.repo)/tree/main" -Headers @{ "User-Agent" = "DocVault-setup" }
        $entry = $tree | Where-Object { $_.path -eq $m.fichier } | Select-Object -First 1
        if ($entry -and $entry.lfs) { $expected = $entry.lfs.oid }
    } catch { Warn "Empreinte de contrôle indisponible pour $($m.fichier)." }
    $ok = $false
    if (Test-Path $dest) {
        if ($expected) { $ok = ((Get-FileHash $dest -Algorithm SHA256).Hash.ToLower() -eq $expected) } else { $ok = $true }
    }
    if (-not $ok) {
        Info "Téléchargement de $($m.nom) ($($m.taille_go) Go)…"
        Download "https://huggingface.co/$($m.repo)/resolve/main/$($m.fichier)" $dest
        if ($expected) {
            Info "Vérification de l'intégrité…"
            $h = (Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()
            if ($h -ne $expected) { Remove-Item $dest; Fail "Fichier corrompu : $($m.fichier). Relancez setup." }
        }
    } else { Info "$($m.nom) : déjà présent et vérifié." }
    return $dest
}
$embedPath = Get-Model $cfgModels.embeddings
$llmPath = Get-Model $p

# ------------------------------------------------------------------ 6. OCR
Step "6/8" "Modèles de reconnaissance de caractères (OCR)"
$ocrDir = Join-Path $Models "ocr"
foreach ($m in $cfgModels.ocr) {
    $dir = Join-Path $ocrDir $m.dossier
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $dest = Join-Path $dir $m.fichier
    $expected = $null
    try {
        $tree = Invoke-RestMethod -Uri "https://huggingface.co/api/models/$($m.repo)/tree/main" -Headers @{ "User-Agent" = "DocVault-setup" }
        $entry = @($tree | ForEach-Object { $_ }) | Where-Object { $_.path -eq $m.fichier } | Select-Object -First 1
        if ($entry -and $entry.lfs) { $expected = $entry.lfs.oid }
    } catch { }
    $ok = (Test-Path $dest) -and ((-not $expected) -or ((Get-FileHash $dest -Algorithm SHA256).Hash.ToLower() -eq $expected))
    if (-not $ok) {
        Info "Téléchargement : $($m.nom)…"
        Download "https://huggingface.co/$($m.repo)/resolve/main/$($m.fichier)" $dest
        if ($expected -and ((Get-FileHash $dest -Algorithm SHA256).Hash.ToLower() -ne $expected)) { Remove-Item $dest; Fail "Fichier OCR corrompu : relancez setup." }
    } else { Info "$($m.nom) : déjà présent et vérifié." }
}

# ------------------------------------------------------------------ 7. LibreOffice
Step "7/8" "LibreOffice (conversions Office et HTML vers PDF)"
$loDir = Join-Path $Rt "libreoffice"
$soffice = Get-ChildItem -Path $loDir -Recurse -Filter soffice.exe -ErrorAction SilentlyContinue | Select-Object -First 1
$officeNote = ""
if (-not $soffice) {
    foreach ($c in @("$env:ProgramFiles\LibreOffice\program\soffice.exe", "${env:ProgramFiles(x86)}\LibreOffice\program\soffice.exe")) {
        if ($c -and (Test-Path $c)) { $soffice = Get-Item $c; Info "LibreOffice déjà installé sur le poste : $c"; break }
    }
}
if (-not $soffice) {
    $freeNow = [math]::Round((Get-PSDrive $drive.Name).Free / 1GB, 1)
    if ($SansOffice) {
        $officeNote = "Non installé à la demande de l'utilisateur (option -SansOffice)."
    } elseif (-not $AvecOffice -and $ramGo -lt 7.5) {
        # 7,5 : un poste vendu « 8 Go » en déclare souvent un peu moins (mémoire réservée à la carte graphique)
        $officeNote = "Non installé : ce poste a $(("$ramGo") -replace "\.", ",") Go de mémoire vive ; avec moins de 8 Go, LibreOffice ralentirait trop le modèle d'IA."
    } elseif (-not $AvecOffice -and $freeNow -lt 3) {
        $officeNote = "Non installé : il ne restait que $(("$freeNow") -replace "\.", ",") Go d'espace libre, LibreOffice en demande environ 3."
    } else {
        try {
            # dernière version stable publiée par The Document Foundation
            $index = (Invoke-WebRequest -Uri "https://download.documentfoundation.org/libreoffice/stable/" -UseBasicParsing).Content
            $versions = [regex]::Matches($index, 'href="(\d+\.\d+\.\d+)/"') | ForEach-Object { $_.Groups[1].Value } | Sort-Object { [version]$_ } -Descending
            $loVer = $versions | Select-Object -First 1
            if (-not $loVer) { throw "version introuvable" }
            $msiName = "LibreOffice_$($loVer)_Win_x86-64.msi"
            $msiUrl = "https://download.documentfoundation.org/libreoffice/stable/$loVer/win/x86_64/$msiName"
            $msi = Join-Path $Rt $msiName
            Info "Téléchargement de LibreOffice $loVer (environ 350 Mo)…"
            Download $msiUrl $msi
            # somme de contrôle publiée par le serveur de LibreOffice
            $shaTxt = (Invoke-WebRequest -Uri "$msiUrl.sha256" -UseBasicParsing).Content
            if ($shaTxt -is [byte[]]) { $shaTxt = [Text.Encoding]::ASCII.GetString($shaTxt) }
            $expected = ($shaTxt.Trim() -split '\s+')[0]
            if ((Get-FileHash $msi -Algorithm SHA256).Hash -ine $expected) { Remove-Item $msi -ErrorAction SilentlyContinue; throw "somme de contrôle incorrecte" }
            Info "Somme de contrôle SHA-256 vérifiée."
            # Extraction sans installation (pas de droits administrateur) avec lessmsi (licence MIT)
            $lessDir = Join-Path $Rt "lessmsi"
            $less = Get-ChildItem -Path $lessDir -Recurse -Filter lessmsi.exe -ErrorAction SilentlyContinue | Select-Object -First 1
            if (-not $less) {
                $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/activescott/lessmsi/releases/latest" -Headers @{ "User-Agent" = "DocVault-setup" }
                $asset = @($rel.assets | ForEach-Object { $_ }) | Where-Object { $_.name -match '^lessmsi-v[\d\.]+\.zip$' } | Select-Object -First 1
                if (-not $asset) { throw "lessmsi introuvable" }
                $zip = Join-Path $Rt $asset.name
                Download $asset.browser_download_url $zip
                Expand-Archive -Path $zip -DestinationPath $lessDir -Force
                Remove-Item $zip
                $less = Get-ChildItem -Path $lessDir -Recurse -Filter lessmsi.exe | Select-Object -First 1
            }
            Info "Extraction de LibreOffice (quelques minutes)…"
            New-Item -ItemType Directory -Force -Path $loDir | Out-Null
            $lessPath = $less.FullName
            Run-Native { & $lessPath x $msi "$loDir\" } | Out-Null
            $soffice = Get-ChildItem -Path $loDir -Recurse -Filter soffice.exe -ErrorAction SilentlyContinue | Select-Object -First 1
            Remove-Item $msi -ErrorAction SilentlyContinue
            if (-not $soffice) { throw "soffice.exe absent après extraction" }
        } catch {
            $officeNote = "LibreOffice n'a pas pu être installé ($($_.Exception.Message)). Relancez setup.cmd pour réessayer."
            $soffice = $null
        }
    }
}
if ($soffice) {
    # test réel : conversion d'un petit fichier texte
    $testDir = Join-Path $Rt "lo-test"
    New-Item -ItemType Directory -Force -Path $testDir | Out-Null
    $txt = Join-Path $testDir "test.txt"
    [IO.File]::WriteAllText($txt, "DocVault : test de conversion", (New-Object Text.UTF8Encoding $false))
    $sofficePath = $soffice.FullName
    $profileUri = "file:///" + ((Join-Path $testDir "profil") -replace "\\", "/")
    Run-Native { & $sofficePath "-env:UserInstallation=$profileUri" --headless --norestore --convert-to pdf --outdir $testDir $txt } | Out-Null
    if (Test-Path (Join-Path $testDir "test.pdf")) { Info "LibreOffice opérationnel : $sofficePath" }
    else {
        $officeNote = "LibreOffice est présent mais la conversion de test a échoué pendant l'installation (voir data\setup.log)."
        $soffice = $null
    }
    Remove-Item $testDir -Recurse -Force -ErrorAction SilentlyContinue
}
if (-not $soffice) {
    Warn $officeNote
    Info "Conséquence : la conversion Word, Excel, PowerPoint ou HTML vers PDF sera indisponible. Tout le reste fonctionne"
    Info "(IA, OCR, éditeur, compression, protection, conversions depuis un PDF). L'application l'indique là où c'est utile."
}

# ------------------------------------------------------------------ 8. Configuration
Step "8/8" "Configuration"
$ngl = if ($usedBackend -eq "cpu") { 0 } else { 99 }
$cfg = [ordered]@{
    llama_server   = $llamaExe
    llama_args     = ($llamaSub -join " ")
    llm_model      = $llmPath
    llm_name       = $p.nom
    llm_ctx        = [int]$p.contexte
    llm_gpu_layers = $ngl
    embed_model    = $embedPath
    profile        = $Profil
    gpu_name       = $gpuName
    backend        = $usedBackend
    ocr_dir        = $ocrDir
    soffice        = $(if ($soffice) { $soffice.FullName } else { "" })
    office_note    = $officeNote
}
$json = $cfg | ConvertTo-Json
[IO.File]::WriteAllText((Join-Path $Data "config.json"), $json, (New-Object Text.UTF8Encoding $false))
Info "Configuration écrite dans data\config.json"

Recap
Write-Host ""
Write-Host "[$(Now)] Installation terminée." -ForegroundColor Green
Write-Host "Pour démarrer DocVault plus tard : double-cliquez sur start.cmd (ou tapez .\start.cmd)."
Stop-Transcript | Out-Null

if (-not $NoStart) {
    Write-Host ""
    Write-Host "Démarrage de DocVault…" -ForegroundColor Cyan
    $env:PYTHONUTF8 = "1"
    $ErrorActionPreference = "Continue"
    & (Join-Path $Root ".venv\Scripts\python.exe") -m docvault
}
