# Gerenciador de commits do marketplace
# Windows PowerShell 5.1+ | Timestamp UTC

$ErrorActionPreference = "Stop"

function Encerrar-Com-Erro([string]$Mensagem) {
    Write-Host "FALHOU: $Mensagem" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " GITHUB - GERENCIADOR DE COMMITS" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# O comando pode ser executado dentro de qualquer subpasta de um repositorio Git.
$raiz = (& git rev-parse --show-toplevel 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $raiz) {
    Encerrar-Com-Erro "Execute o script dentro de um repositorio Git."
}
$raiz = ([string]$raiz).Trim()

Push-Location $raiz
try {
    $branch = (& git branch --show-current).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $branch) {
        Encerrar-Com-Erro "Nao ha uma branch ativa (HEAD detached?)."
    }

    & git remote get-url origin *> $null
    if ($LASTEXITCODE -ne 0) {
        Encerrar-Com-Erro "Remote 'origin' nao configurado."
    }

    # Nao incluir arquivos automaticamente: exigir staging explicito.
    & git diff --cached --quiet
    $codigoDiff = $LASTEXITCODE
    if ($codigoDiff -eq 0) {
        Write-Host "Nenhum arquivo preparado para commit." -ForegroundColor Yellow
        Write-Host "Use git add para selecionar os arquivos e execute novamente."
        exit 0
    }
    if ($codigoDiff -ne 1) {
        Encerrar-Com-Erro "Nao foi possivel verificar os arquivos preparados."
    }

    Write-Host "Arquivos preparados:" -ForegroundColor Cyan
    & git diff --cached --stat
    if ($LASTEXITCODE -ne 0) {
        Encerrar-Com-Erro "Falha ao listar arquivos preparados."
    }

    & git diff --cached --check
    if ($LASTEXITCODE -ne 0) {
        Encerrar-Com-Erro "O Git encontrou problemas no diff preparado."
    }

    Write-Host ""
    $etapaInformada = Read-Host "Nome da etapa (ex.: authentication_audit_scripts)"
    $etapa = $etapaInformada.Trim().ToLowerInvariant()
    $etapa = $etapa -replace '[^a-z0-9]+', '_'
    $etapa = $etapa.Trim('_')

    if ([string]::IsNullOrWhiteSpace($etapa)) {
        Encerrar-Com-Erro "Informe um nome de etapa com letras ou numeros."
    }

    $timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddHHmmss")
    $mensagem = "${timestamp}_${etapa}"

    Write-Host ""
    Write-Host "Branch: $branch"
    Write-Host "Commit proposto:" -ForegroundColor Cyan
    Write-Host $mensagem -ForegroundColor White
    Write-Host ""

    $confirmacao = (Read-Host "Deseja realizar o commit '$mensagem' e enviar ao GitHub? (Y/N)").Trim()
    if ($confirmacao -notmatch '^(?i:y|yes)$') {
        Write-Host "CANCELADO: nenhum commit realizado." -ForegroundColor Yellow
        exit 0
    }

    & git commit -m $mensagem
    if ($LASTEXITCODE -ne 0) {
        Encerrar-Com-Erro "Nao foi possivel criar o commit. Nenhum push foi feito."
    }

    Write-Host "PASSOU: Commit criado com sucesso!" -ForegroundColor Green
    & git push origin $branch
    if ($LASTEXITCODE -ne 0) {
        Encerrar-Com-Erro "Commit local criado, mas o push falhou. Verifique a conexao e tente 'git push origin $branch'."
    }

    Write-Host "PASSOU: Push realizado para origin/$branch." -ForegroundColor Green
    Write-Host "Commit: $mensagem" -ForegroundColor Cyan
    & git log -1 --format="Hash: %h"
}
finally {
    Pop-Location
}
