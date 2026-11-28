# Hook "Stop" de Claude Code: abans que Claude acabi una resposta,
# si hi ha canvis al codi, executa pytest. Si falla, Claude ha de continuar i arreglar-ho.
# Codi de sortida 2 = bloqueja l'aturada i envia el missatge a Claude.

$ErrorActionPreference = 'Continue'

# Llegeix l'event JSON que envia Claude Code per stdin
$raw = [Console]::In.ReadToEnd()
$data = $null
try { $data = $raw | ConvertFrom-Json } catch { }

# Evita bucles infinits: si ja estem continuant per culpa d'aquest hook, no tornis a bloquejar
if ($data -and $data.stop_hook_active) { exit 0 }

$root = $env:CLAUDE_PROJECT_DIR
if (-not $root) { $root = (Get-Location).Path }
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { exit 0 }

Push-Location $root
try {
    # Només si hi ha canvis a fitxers de codi o contingut
    $changes = git status --porcelain 2>$null | Where-Object { $_ -match '\.(py|html|css|js|json|toml)$' }
    if (-not $changes) { exit 0 }

    $output = & $python -m pytest -q -x --no-header -p no:cacheprovider 2>&1 | Out-String
    $code = $LASTEXITCODE
}
finally {
    Pop-Location
}

# 0 = tot verd, 5 = no s'han trobat tests
if ($code -eq 0 -or $code -eq 5) { exit 0 }

$tail = ($output -split "`r?`n" | Select-Object -Last 40) -join "`n"
[Console]::Error.WriteLine("pytest falla (codi $code). Arregla-ho abans d'acabar, o explica per què no es pot:`n$tail")
exit 2
