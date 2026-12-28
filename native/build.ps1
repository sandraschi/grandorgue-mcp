$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$RepoName = Split-Path -Leaf $Root
$Triple = "x86_64-pc-windows-msvc"
$ResourceDir = "$PSScriptRoot\resources"
$DevDir = "$PSScriptRoot\binaries"
New-Item -ItemType Directory -Force -Path $ResourceDir, $DevDir | Out-Null

Write-Host "=== ${RepoName} Tauri Release Build ===" -ForegroundColor Cyan

# Step 0: Operator port (WEBAPP_PORTS.md grandorgue-mcp-native), never the dev 11010.
# backend.rs and the frontend's baked API base must agree (no CSP is set).
$BACKEND_PORT = 11298
$rsPort = [regex]::Match((Get-Content "$PSScriptRoot\src\backend.rs" -Raw), 'const BACKEND_PORT: u16 = (\d+);').Groups[1].Value
if ($rsPort -ne "$BACKEND_PORT") { throw "backend.rs BACKEND_PORT is '$rsPort', build expects $BACKEND_PORT" }
$env:VITE_API_BASE = "http://127.0.0.1:$BACKEND_PORT"
$Version = (Get-Content "$PSScriptRoot\tauri.conf.json" -Raw | ConvertFrom-Json).version
Write-Host "  Operator port: $BACKEND_PORT (backend.rs, VITE_API_BASE); version $Version" -ForegroundColor Green

# Step 1: TypeScript lint gate + frontend build
$frontendDirs = @("web_sota", "webapp/frontend", "webapp")
foreach ($dir in $frontendDirs) {
    $frontend = Join-Path $Root $dir
    if (Test-Path "$frontend\package.json") {
        Write-Host "-> [1/4] Building frontend ($dir)..." -ForegroundColor Yellow
        Push-Location $frontend
        npm install --silent 2>$null

        Write-Host "  tsc --noEmit..." -ForegroundColor Gray
        $tscOut = npx tsc --noEmit 2>&1
        $tscExit = $LASTEXITCODE
        if ($tscExit -ne 0) {
            Write-Host "  TypeScript compilation FAILED - fix errors before building NSIS" -ForegroundColor Red
            Write-Host $tscOut
            throw "TypeScript compilation failed - fix all errors before building NSIS installer"
        }

        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
        Pop-Location
        break
    }
}

# Step 2: Verify entry point exists before PyInstaller
Write-Host "-> [2/4] PyInstaller backend..." -ForegroundColor Yellow
$specFile = "$Root\${RepoName}-backend.spec"
if (Test-Path $specFile) {
    $entryFile = "$Root\run_server.py"
    if (-not (Test-Path $entryFile)) {
        throw "run_server.py not found at $entryFile - the spec file '$specFile' references this as the entry point."
    }

    Push-Location $Root
    # Patch fastmcp to not crash on missing metadata
    $fm = "$Root\.venv\Lib\site-packages\fastmcp\__init__.py"
    if (Test-Path $fm) {
        $c = Get-Content $fm -Raw
        if ($c -match 'except PackageNotFoundError:\s+    __version__ = _version\("fastmcp"\)') {
            $c = $c -replace 'except PackageNotFoundError:\s+    __version__ = _version\("fastmcp"\)', 'except PackageNotFoundError:
    try:
        __version__ = _version("fastmcp")
    except PackageNotFoundError:
        __version__ = "0.0.0"'
            Set-Content $fm -Value $c -Encoding utf8
            Write-Host "  Patched fastmcp metadata fallback" -ForegroundColor Yellow
        }
    }
    $pyiExe = "$Root\.venv\Scripts\pyinstaller.exe"
    if (-not (Test-Path $pyiExe)) {
        Write-Host "  Installing pyinstaller in project venv..." -ForegroundColor Yellow
        uv add --dev pyinstaller
    }
    Remove-Item "$Root\dist\${RepoName}-backend.exe" -Force -ErrorAction SilentlyContinue
    & $pyiExe "$specFile" --clean --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

    # Gate: smoke-test the frozen binary
    $frozenExe = "$Root\dist\${RepoName}-backend.exe"
    Write-Host "  Smoke-testing frozen binary..." -ForegroundColor Yellow
    $testPort = 11999
    $oldPort = $env:PORT; $oldTauri = $env:GRANDORGUE_TAURI
    $env:PORT = "$testPort"; $env:GRANDORGUE_TAURI = "1"
    $testProc = Start-Process -FilePath $frozenExe -NoNewWindow -PassThru -RedirectStandardError "$Root\dist\pyi-crash.log"
    $env:PORT = $oldPort; $env:GRANDORGUE_TAURI = $oldTauri
    # Poll /health (cold start of a onefile exe can take 20 s+), then prove that this
    # version runs and that the MIDI library made it into the exe.
    $health = $null
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline -and -not $testProc.HasExited -and -not $health) {
        Start-Sleep -Seconds 3
        try { $health = Invoke-RestMethod "http://127.0.0.1:$testPort/health" -TimeoutSec 3 } catch { }
    }
    $caps = $null; $midi = $null
    if ($health) {
        try { $caps = Invoke-RestMethod "http://127.0.0.1:$testPort/api/capabilities" -TimeoutSec 10 } catch { }
        try { $midi = Invoke-RestMethod "http://127.0.0.1:$testPort/api/midi/ports" -TimeoutSec 10 } catch { }
    }
    # BUG-104: Kill() leaves the onefile child holding the exe; kill the tree.
    if (-not $testProc.HasExited) { & taskkill.exe /F /T /PID $testProc.Id 2>$null | Out-Null }
    if (-not $health) {
        $crash = Get-Content "$Root\dist\pyi-crash.log" -Raw -ErrorAction SilentlyContinue
        throw "Frozen binary never answered /health on $testPort (exited: $($testProc.HasExited)):`n$crash"
    }
    if ($caps.version -ne $Version) { throw "Frozen binary reports version '$($caps.version)', expected $Version" }
    # Windows always has a wavetable synth output, so an empty list means no MIDI library.
    if (-not $midi.outputs) { throw "Frozen binary lists no MIDI outputs: mido/rtmidi is missing from the bundle" }
    Write-Host "  Frozen HTTP smoke PASSED: version $($caps.version), $(@($caps.tools).Count) tools, MIDI ports: $($midi | ConvertTo-Json -Compress)" -ForegroundColor Green

    # Frozen stdio handshake (initialize + tools/list), the .exe as an AI client launches it.
    $probe = 'D:\Dev\repos\mcp-central-docs\scripts\mcp-stdio-probe.py'
    if (Test-Path $probe) {
        & "$Root\.venv\Scripts\python.exe" $probe $frozenExe
        if ($LASTEXITCODE -ne 0) { throw "Frozen stdio handshake failed" }
    } else {
        Write-Host "  WARNING: $probe not found, stdio handshake not checked" -ForegroundColor DarkYellow
    }
    Start-Sleep -Seconds 2
    Remove-Item "$Root\dist\pyi-crash.log" -Force -ErrorAction SilentlyContinue
    Pop-Location
} else {
    throw "Backend spec file not found at $specFile - create ${RepoName}-backend.spec before building NSIS."
}

# Step 3: Embed in Tauri resources (+ dev fallback) with size gate
Write-Host "-> [3/4] Embedding backend..." -ForegroundColor Yellow
$src = "$Root\dist\${RepoName}-backend.exe"
if (-not (Test-Path $src)) { throw "Backend exe not found at $src - PyInstaller step failed" }

$sizeMB = (Get-Item $src).Length / 1MB
if ($sizeMB -lt 5) {
    throw "Backend exe is only $([math]::Round($sizeMB, 1)) MB at $src - PyInstaller produced an empty/broken binary."
}
Copy-Item $src "$ResourceDir\${RepoName}-backend.exe" -Force
Copy-Item $src "$DevDir\${RepoName}-backend-$Triple.exe" -Force
Write-Host "  Backend exe: $sizeMB MB" -ForegroundColor Green

# Bundle .env.example (NOT .env - dev .env has personal API keys)
$envExample = "$Root\.env.example"
if (Test-Path $envExample) {
    Copy-Item $envExample "$ResourceDir\.env.example" -Force
    Write-Host "  Bundled .env.example " -ForegroundColor Green
} else {
    Write-Host "  WARNING: .env.example not found at repo root" -ForegroundColor DarkYellow
    Set-Content -Path "$ResourceDir\.env.example" -Value "# Empty - configure via Settings page" -Encoding utf8
}

# Step 4: Single NSIS installer
Write-Host "-> [4/4] Tauri NSIS bundle..." -ForegroundColor Yellow
Push-Location $PSScriptRoot
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
npx @tauri-apps/cli build --bundles nsis
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed with exit code $LASTEXITCODE" }
Pop-Location
$shell = "$PSScriptRoot\target\release\grandorgue-mcp-native.exe"
if ([Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($shell)).Contains("VCRUNTIME140.dll")) {
    throw "$shell needs VCRUNTIME140.dll and would not start on a clean PC (see .cargo/config.toml)"
}

# Stage to repo dist/
$distDir = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$nsisDir = "$PSScriptRoot\target\release\bundle\nsis"
$built = Get-ChildItem "$nsisDir\*_${Version}_x64-setup.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $built) { throw "No NSIS installer for version $Version in $nsisDir" }
# Release contract name: {repo}-{version}-setup.exe
$shipped = Join-Path $distDir "${RepoName}-${Version}-setup.exe"
Copy-Item $built.FullName $shipped -Force
# A stray backend copy next to the shell would shadow the bundled resource.
Remove-Item "$PSScriptRoot\target\release\${RepoName}-backend.exe" -Force -ErrorAction SilentlyContinue

Write-Host "=== Build complete ===" -ForegroundColor Green
Write-Host "Ship: $shipped ($([math]::Round((Get-Item $shipped).Length / 1MB, 1)) MB)"
