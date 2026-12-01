<#
    build.ps1 - one-command build of the FINAL PHASEINV2 installer (2026-08-22).

    Brand-new, self-contained build. It produces a single ready-to-ship setup
    executable from TODAY's application code:

        D:\PHASEINV2\dist\PHASEINV2_Setup.exe

    Steps:
      1. Locate Python 3.11 and Inno Setup 6.
      2. Clean this build's previous output (dist / build / Output only).
      3. Create/reuse an isolated build virtualenv + install requirements + PyInstaller.
      4. Freeze the GUI app       -> dist\PHASEINV2\PHASEINV2.exe   (onedir, windowed).
      5. Freeze the config helper  -> dist\phaseinv2-config.exe      (onefile, console).
      6. Validate the frozen bundle (libraries, Qt, assets, today's templates) + smoke test.
      7. Compile setup.iss with Inno Setup 6.
      8. Copy the final installer to D:\PHASEINV2\dist and print path/size/SHA-256.

    The database password is never handled here - it is entered by the user at
    install time only.

    IMPORTANT (PowerShell 5.1): do NOT pipe this script through `2>&1`. PyInstaller
    logs INFO to stderr; the redirect turns every line into a NativeCommandError
    and the build reports failure while actually succeeding. Just run:
        .\installer_final\build.ps1
#>
[CmdletBinding()]
param(
    [string]$InnoCompiler = '',
    [string]$PythonExe = '',
    # v4.19.0: a LIMITED installer. -HiddenTemplates <file> ships that file as
    # {app}\hidden_templates.txt (picker labels to hide, see
    # app/ui/screens/template_visibility.py); -SetupName names the setup EXE so it
    # never overwrites the full PHASEINV2_Setup.exe. Both empty = the normal full build.
    [string]$HiddenTemplates = '',
    [string]$SetupName = ''
)

$ErrorActionPreference = 'Stop'

function Write-Step($m) { Write-Host "[..] $m" -ForegroundColor Cyan }
function Write-Ok($m)   { Write-Host "[OK] $m" -ForegroundColor Green }
function Write-Err($m)  { Write-Host "[!!] $m" -ForegroundColor Red }

$InstallerDir = Split-Path -Parent $MyInvocation.MyCommand.Path   # ...\installer_final
$ProjectRoot  = Split-Path -Parent $InstallerDir                  # ...\InvoicesKSA_publish
$RepoRoot     = Split-Path -Parent $ProjectRoot                   # D:\PHASEINV2
$VenvDir      = Join-Path $InstallerDir '.buildvenv'
$DistDir      = Join-Path $InstallerDir 'dist'
$BuildDir     = Join-Path $InstallerDir 'build'
$OutputDir    = Join-Path $InstallerDir 'Output'
$IssPath      = Join-Path $InstallerDir 'setup.iss'
$AppSpec      = Join-Path $InstallerDir 'app.spec'
$ConfigSpec   = Join-Path $InstallerDir 'config.spec'
$Constraints  = Join-Path $InstallerDir 'build-constraints.txt'
if ($HiddenTemplates -and -not $SetupName) { throw 'A limited build (-HiddenTemplates) needs its own -SetupName.' }
if ($SetupName -and -not $HiddenTemplates) { throw '-SetupName is only for a limited build (-HiddenTemplates).' }
if ($HiddenTemplates) {
    $HiddenTemplates = (Resolve-Path $HiddenTemplates).Path
    if ($SetupName -eq 'PHASEINV2_Setup') { throw 'A limited build must not reuse the full installer name.' }
}
$SetupBase    = if ($SetupName) { $SetupName -replace '\.exe$', '' } else { 'PHASEINV2_Setup' }
$FinalName    = "$SetupBase.exe"
$FinalDistDir = Join-Path $RepoRoot 'dist'
$FinalPath    = Join-Path $FinalDistDir $FinalName

# --- input validation -------------------------------------------------------
foreach ($f in @($IssPath, $AppSpec, $ConfigSpec, $Constraints)) {
    if (-not (Test-Path $f)) { throw "Missing build input: $f" }
}

# app.spec's collect_submodules('app') imports ``app`` from the CURRENT directory.
# Started from anywhere else it silently finds nothing and only the statically
# imported modules ship (2026-11-03: 70 modules missing). Always build from here.
Set-Location $ProjectRoot

# --- locate Python ----------------------------------------------------------
if (-not $PythonExe) {
    $known = 'C:\Users\hp\AppData\Local\Programs\Python\Python311\python.exe'
    if (Test-Path $known) { $PythonExe = $known }
}
if (-not $PythonExe) {
    $pyLauncher = (Get-Command py.exe -ErrorAction SilentlyContinue)
    if ($pyLauncher) {
        $probe = & $pyLauncher.Source -3.11 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $probe) { $PythonExe = $probe.Trim() }
    }
}
if (-not $PythonExe) { $PythonExe = (Get-Command python.exe -ErrorAction SilentlyContinue).Source }
if (-not $PythonExe) { throw 'Python 3.11 was not found. Pass -PythonExe <path>.' }
Write-Ok "Python: $PythonExe"

# --- locate Inno Setup ------------------------------------------------------
if (-not $InnoCompiler) {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { $InnoCompiler = $c; break } }
}
if (-not (Test-Path $InnoCompiler)) { throw "Inno Setup compiler (ISCC.exe) not found. Pass -InnoCompiler <path>." }
Write-Ok "Inno Setup: $InnoCompiler"

# --- 1) clean ---------------------------------------------------------------
Write-Step 'Cleaning previous build output'
foreach ($d in @($DistDir, $BuildDir, $OutputDir)) {
    if (Test-Path $d) { Remove-Item -Recurse -Force $d }
}
New-Item -ItemType Directory -Force -Path $DistDir, $OutputDir, $FinalDistDir | Out-Null

# --- 2) build venv ----------------------------------------------------------
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$venvOk = $false
if (Test-Path $VenvPython) {
    & $VenvPython -c "import encodings" 2>$null
    if ($LASTEXITCODE -eq 0) { $venvOk = $true }
}
if (-not $venvOk) {
    if (Test-Path $VenvDir) { Remove-Item -Recurse -Force $VenvDir }
    Write-Step 'Creating build virtual environment'
    & $PythonExe -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the build virtual environment.' }
    $VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
}

Write-Step 'Installing build dependencies (requirements.txt + PyInstaller, pinned by build-constraints.txt)'
& $VenvPython -m pip install --upgrade pip | Out-Null
& $VenvPython -m pip install -r (Join-Path $ProjectRoot 'requirements.txt') pyinstaller -c $Constraints
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

# --- 3) freeze the GUI app --------------------------------------------------
Write-Step 'Freezing PHASEINV2.exe (GUI, onedir, from app.spec)'
& $VenvPython -m PyInstaller --noconfirm --clean --distpath $DistDir --workpath $BuildDir $AppSpec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed for PHASEINV2.exe.' }

# --- 4) freeze the config helper -------------------------------------------
Write-Step 'Freezing phaseinv2-config.exe (console, onefile, from config.spec)'
& $VenvPython -m PyInstaller --noconfirm --clean --distpath $DistDir --workpath $BuildDir $ConfigSpec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed for phaseinv2-config.exe.' }

# --- 4b) limited build: ship the hidden-templates list next to the app exe ---
$HiddenTarget = Join-Path $DistDir 'PHASEINV2\hidden_templates.txt'
if ($HiddenTemplates) {
    Copy-Item -Force $HiddenTemplates $HiddenTarget
    $profileLines = @(Get-Content -Encoding UTF8 $HiddenTarget | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') })
    $hiddenCount  = @($profileLines | Where-Object { -not $_.StartsWith('@') }).Count
    $firstLines   = @($profileLines | Where-Object { $_.StartsWith('@') })
    foreach ($d in $firstLines) {
        if ($d -notmatch '^@first\s+[1-9][0-9]*$') { throw "Bad directive in $HiddenTemplates : '$d' (expected '@first N')." }
    }
    $firstNote = if ($firstLines.Count) { "; every picker limited by '$($firstLines[-1])'" } else { '' }
    Write-Ok "LIMITED build: $hiddenCount template labels hidden$firstNote ($HiddenTemplates)"
} elseif (Test-Path $HiddenTarget) {
    Remove-Item -Force $HiddenTarget
}

# --- 5) validate frozen inputs ---------------------------------------------
Write-Step 'Validating frozen outputs'
$AppExe    = Join-Path $DistDir 'PHASEINV2\PHASEINV2.exe'
$ConfigExe = Join-Path $DistDir 'phaseinv2-config.exe'
foreach ($f in @($AppExe, $ConfigExe)) {
    if (-not (Test-Path $f)) { throw "Expected build artifact missing: $f" }
}
$internal = Join-Path $DistDir 'PHASEINV2\_internal'
$missing = @()
$checks = [ordered]@{
    'PySide6 runtime'                     = (Test-Path (Join-Path $internal 'PySide6'))
    'Qt platform plugin'                  = (Get-ChildItem -Path $internal -Recurse -Filter 'qwindows.dll' -ErrorAction SilentlyContinue | Select-Object -First 1)
    'QtWebEngine (ZATCA preview/PDF)'     = (Get-ChildItem -Path $internal -Recurse -Filter 'QtWebEngineProcess.exe' -ErrorAction SilentlyContinue | Select-Object -First 1)
    'psycopg driver'                      = (Test-Path (Join-Path $internal 'psycopg')) -or (Get-ChildItem -Path $internal -Recurse -Filter '_psycopg*.pyd' -ErrorAction SilentlyContinue | Select-Object -First 1)
    'cryptography (DPAPI/Fernet)'         = (Test-Path (Join-Path $internal 'cryptography'))
    'migrations bundled'                  = (Get-ChildItem -Path $internal -Recurse -Filter '001_create_core_schema.sql' -ErrorAction SilentlyContinue | Select-Object -First 1)
    'full schema bundled (auto-provision)'= (Test-Path (Join-Path $internal 'app\database\schema\full_schema.sql'))
    'ZATCA assets'                        = (Get-ChildItem -Path $internal -Recurse -Filter 'tax-invoice-title.png' -ErrorAction SilentlyContinue | Select-Object -First 1)
}

# Print templates are imported lazily inside the screens' button handlers, so a
# missing one raises nothing at start-up - it only fails when a user clicks معاينة.
# Each template module is therefore verified as a file. This build's list includes
# TODAY's new templates (v9/v10/v11 + phase-1) so a fresh build cannot ship without them.
# v4.14.0 (2026-10-07): + invoice templates v12..v21, vouchers v10..v12, simplified
# receipt, and the image assets the new fixed-brand / replica templates load at print time.
$screensDir = Join-Path $internal 'app\ui\screens'
$templateModules = @(
    'saudi_invoice_print.py', 'saudi_invoice_print_v2.py', 'saudi_invoice_print_v3.py',
    'saudi_invoice_print_v4.py', 'saudi_invoice_print_v5.py', 'saudi_invoice_print_v6.py',
    'saudi_invoice_print_v7.py', 'saudi_invoice_print_v8.py',
    'saudi_invoice_print_v9.py', 'saudi_invoice_print_v10.py', 'saudi_invoice_print_v11.py',
    'saudi_invoice_print_v12.py', 'saudi_invoice_print_v13.py', 'saudi_invoice_print_v14.py',
    'saudi_invoice_print_v15.py', 'saudi_invoice_print_v16.py', 'saudi_invoice_print_v17.py',
    'saudi_invoice_print_v18.py', 'saudi_invoice_print_v19.py', 'saudi_invoice_print_v20.py',
    'saudi_invoice_print_v21.py', 'saudi_invoice_print_v22.py', 'saudi_invoice_print_v23.py',
    'saudi_invoice_print_v24.py', 'saudi_invoice_print_v25.py', 'saudi_invoice_print_v26.py',
    'saudi_invoice_print_v27.py', 'saudi_invoice_print_v28.py', 'saudi_invoice_print_kit.py',
    # v4.16.0 (2026-10-22): «أفنان جيزان» (v29), «بنشر» (v30), «ثمار اليرموك» (v31).
    'saudi_invoice_print_v29.py', 'saudi_invoice_print_v30.py', 'saudi_invoice_print_v31.py',
    # v4.17.0 (2026-11-03): v32..v39 Access replicas, «نموذج الذهب» (v40), «متكاملة جديد» (v41),
    # vouchers «سند النخبة» (v13), «سند الذهب» (v14), «سند المتكاملة» (v15).
    'saudi_invoice_print_v32.py', 'saudi_invoice_print_v33.py', 'saudi_invoice_print_v34.py',
    'saudi_invoice_print_v35.py', 'saudi_invoice_print_v36.py', 'saudi_invoice_print_v37.py',
    'saudi_invoice_print_v38.py', 'saudi_invoice_print_v39.py', 'saudi_invoice_print_v40.py',
    'saudi_invoice_print_v41.py', 'saudi_receipt_voucher_print_v13.py',
    'saudi_receipt_voucher_print_v14.py', 'saudi_receipt_voucher_print_v15.py',
    # v4.18.0 (2026-11-08): «الجهني» (v42), «البساتين» (v43), «فاكهة الصيف» (v44).
    'saudi_invoice_print_v42.py', 'saudi_invoice_print_v43.py', 'saudi_invoice_print_v44.py',
    'saudi_invoice_print_phase1.py', 'saudi_voucher_print_phase1.py',
    'saudi_receipt_voucher_print.py', 'saudi_receipt_voucher_print_v10.py',
    'saudi_receipt_voucher_print_v11.py', 'saudi_receipt_voucher_print_v12.py',
    'saudi_receipt_voucher_print_gallery.py',
    'saudi_simplified_invoice_print.py', 'customer_statement_print.py',
    'cashier_receipt_print.py', 'invoice_pagination.py',
    # v4.15.0 (2026-10-21): the two new screens and their print layouts.
    'balance_confirmations_screen.py', 'balance_confirmation_print.py',
    'balance_confirmation_print_templates.py',
    'supply_contracts_screen.py', 'supply_contract_print.py',
    'supply_contract_print_templates.py'
)
foreach ($m in $templateModules) {
    $checks["print template: $m"] = (Test-Path (Join-Path $screensDir $m))
}
# Every app module in the source tree must be in the bundle as a file (the spec
# collects them all); a short list means collect_submodules('app') found nothing.
$notBundled = @(Get-ChildItem -Path (Join-Path $ProjectRoot 'app') -Recurse -Filter '*.py' |
    Where-Object { $_.FullName -notlike '*\__pycache__\*' } |
    ForEach-Object { $_.FullName.Substring($ProjectRoot.Length + 1) } |
    Where-Object { -not (Test-Path (Join-Path $internal $_)) })
$checks['every app module bundled'] = ($notBundled.Count -eq 0)
foreach ($m in $notBundled) { Write-Err "app module not bundled: $m" }
$assetsDir = Join-Path $internal 'app\ui\assets\saudi_invoice'
foreach ($a in @('atyaf_header.png', 'atyaf_footer.png', 'riyal_symbol.png', 'mawsim_fruitseason_logo.png',
                  'noto_naskh_arabic_regular.woff2', 'noto_naskh_arabic_bold.woff2',
                  'inter_latin_400.woff2', 'inter_latin_600.woff2', 'inter_latin_700.woff2',
                  'inter_latin_800.woff2', 'cairo_arabic_400.woff2', 'cairo_arabic_600.woff2',
                  'cairo_arabic_700.woff2', 'cairo_latin_400.woff2', 'cairo_latin_600.woff2',
                  'cairo_latin_700.woff2', 'dejavu_sans_arabic.woff2',
                  # v4.17.0
                  'lalezar_arabic_400.woff2', 'readex_pro_arabic_wght.woff', 'gold_riyal_symbol.png',
                  'oiic_logo.png', 'lato_medium_latin.woff', 'lato_bold_latin.woff',
                  'dejavu_sans_bold_arabic.woff',
                  # v4.18.0
                  'amiri_arabic_700.woff2', 'almarai_arabic_400.woff2', 'almarai_arabic_700.woff2',
                  'almarai_latin_400.woff2', 'almarai_latin_700.woff2')) {
    $checks["print asset: $a"] = (Test-Path (Join-Path $assetsDir $a))
}
foreach ($k in $checks.Keys) {
    if ($checks[$k]) { Write-Ok "bundled: $k" } else { Write-Err "NOT FOUND in bundle: $k"; $missing += $k }
}

# The installer must never carry the developer's data or secrets: the client keeps
# its own database. (v4.14.0 and earlier shipped .tmp_access_export\*.csv by mistake.)
# Names are checked across the whole bundle; data-file extensions only under the
# app package (third-party libraries may legitimately ship .csv/.pdf files).
$leaks = @(Get-ChildItem -Path (Join-Path $DistDir 'PHASEINV2') -Recurse -Force -ErrorAction SilentlyContinue |
    Where-Object {
        $_.Name -in @('.env', '.tmp_access_export') -or
        $_.Name -like 'crm-connection*.json' -or
        $_.Extension -in @('.dump', '.bak')
    })
$leaks += @(Get-ChildItem -Path (Join-Path $internal 'app') -Recurse -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension -in @('.csv', '.pdf', '.xlsx', '.json') -or $_.Name -eq 'Backups' })
if ($leaks.Count -gt 0) {
    foreach ($l in $leaks) { Write-Err "must not ship: $($l.FullName)" }
    $missing += 'no developer data/secrets in bundle'
} else {
    Write-Ok 'no developer data/secrets in bundle'
}

# Runtime smoke test: the frozen config helper exercises the packaged app.config
# import stack. If the app package or its pure-Python deps were not archived, it fails.
Write-Step 'Smoke-testing frozen phaseinv2-config.exe'
$smoke = (& $ConfigExe detect-ips | Out-String)
if ($LASTEXITCODE -eq 0 -and $smoke -match '"ok":\s*true') {
    Write-Ok 'frozen config helper runs (app package + deps import OK)'
} else {
    Write-Err "frozen config helper smoke test failed: $smoke"
    $missing += 'frozen app package import'
}
if ($missing.Count -gt 0) { throw "Build is missing required runtime components: $($missing -join ', ')" }

# --- 6) compile the installer ----------------------------------------------
Write-Step 'Compiling the Inno Setup installer'
& $InnoCompiler "/F$SetupBase" $IssPath
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }

$CompiledExe = Join-Path $OutputDir $FinalName
if (-not (Test-Path $CompiledExe)) { throw "Installer was not produced: $CompiledExe" }

# --- 7) copy to the final destination --------------------------------------
Copy-Item -Force $CompiledExe $FinalPath
if (-not (Test-Path $FinalPath)) { throw "Final installer missing: $FinalPath" }

# --- 8) report --------------------------------------------------------------
$item = Get-Item $FinalPath
$sizeMB = [Math]::Round($item.Length / 1MB, 2)
$sha = (Get-FileHash -Algorithm SHA256 $FinalPath).Hash

Write-Host ''
Write-Ok '================= BUILD COMPLETE ================='
Write-Host "Installer path : $FinalPath"
Write-Host "File name      : $FinalName"
Write-Host "File size      : $sizeMB MB ($($item.Length) bytes)"
Write-Host "SHA-256        : $sha"
Write-Host "App exe (after install): {app}\PHASEINV2.exe"
Write-Host "Config profile : C:\ProgramData\PHASEINV2\connection.json"
Write-Host "Install logs   : C:\ProgramData\PHASEINV2\logs"
Write-Ok '================================================='
