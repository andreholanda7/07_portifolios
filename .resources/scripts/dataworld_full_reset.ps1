# Data World - Full reset do ambiente de dados local
# Windows PowerShell 5.1+ | Timestamp UTC
# Uso: .\dataworld_full_reset.ps1 [-RaizPortfolio 'D:\07_portifolio']

param([string]$RaizPortfolio = 'D:\07_portifolio')

$ErrorActionPreference = 'Stop'

# ========================================
# CONFIGURACAO DO ESCOPO
# ========================================

$PastasReset = @(
    '04_lakehouse/01_bronze'
    '04_lakehouse/02_silver'
    '05_warehouse/04_gold'
    '05_warehouse/03_gold'
    '05_warehouse/gold'
    '99_logs'
)
$ArquivosPreservados = @('.gitkeep', '.gitignore')

# ========================================
# FUNCOES DE INVENTARIO E VALIDACAO
# ========================================

function Testar-Link($Item) {
    return [bool]($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)
}

function Resolver-PastaLocal([string]$Projeto, [string]$Relativo) {
    $caminho = $Projeto
    foreach ($parte in ($Relativo -split '/')) {
        $caminho = Join-Path $caminho $parte
        $item = Get-Item -LiteralPath $caminho -Force -ErrorAction SilentlyContinue
        if ($item -and ((Testar-Link $item) -or -not $item.PSIsContainer)) {
            throw "Pasta local invalida: $caminho"
        }
    }
    return $caminho
}

function Ler-Arquivos([string]$Pasta, [bool]$EmArchive) {
    foreach ($item in (Get-ChildItem -LiteralPath $Pasta -Force | Sort-Object Name)) {
        if (Testar-Link $item) { throw "Link ou junction no escopo: $($item.FullName)" }
        if ($item.PSIsContainer) {
            Ler-Arquivos $item.FullName ($EmArchive -or $item.Name -in @('archive', 'archives'))
        }
        elseif ($item.Extension -eq '.lock') {
            throw "Bloqueio encontrado: $($item.FullName). Encerre a rotina e verifique o lock."
        }
        elseif ($EmArchive -and $item.Name -notin $ArquivosPreservados) {
            $item
        }
    }
}

function Criar-Plano([string]$Projeto) {
    $entrada = Resolver-PastaLocal $Projeto '03_input_files'
    $lakehouse = Resolver-PastaLocal $Projeto '04_lakehouse'
    if (-not ([IO.Directory]::Exists($entrada) -or [IO.Directory]::Exists($lakehouse))) {
        throw 'O projeto precisa ter 03_input_files ou 04_lakehouse.'
    }

    $nomes = @{}
    if ([IO.Directory]::Exists($entrada)) {
        foreach ($item in (Get-ChildItem -LiteralPath $entrada -Force)) { $nomes[$item.Name] = $true }
    }

    $copias = @()
    $exclusoes = @()
    foreach ($relativo in $PastasReset) {
        $pasta = Resolver-PastaLocal $Projeto $relativo
        if (-not [IO.Directory]::Exists($pasta)) { continue }

        $arquivados = @(Ler-Arquivos $pasta $false)
        if ($relativo -ne '99_logs') {
            foreach ($origem in $arquivados) {
                $nome = $origem.Name
                $indice = 1
                while ($nomes.ContainsKey($nome)) {
                    $nome = '{0}__restored_{1:000}{2}' -f $origem.BaseName, $indice, $origem.Extension
                    $indice++
                }
                $nomes[$nome] = $true
                $copias += [pscustomobject]@{
                    Origem = $origem.FullName
                    Destino = Join-Path $entrada $nome
                }
            }
        }

        foreach ($item in (Get-ChildItem -LiteralPath $pasta -Force | Sort-Object Name)) {
            if ($item.Name -notin $ArquivosPreservados) {
                $exclusoes += [pscustomobject]@{ Caminho = $item.FullName; Pasta = $item.PSIsContainer }
            }
        }
    }
    return [pscustomobject]@{ Entrada = $entrada; Copias = $copias; Exclusoes = $exclusoes }
}

# ========================================
# FUNCOES DE EXECUCAO E RECUPERACAO
# ========================================

function Mover-ItemLocal([string]$Origem, [string]$Destino, [bool]$Pasta) {
    if ($Pasta) { [IO.Directory]::Move($Origem, $Destino) }
    else { [IO.File]::Move($Origem, $Destino) }
}

function Executar-Reset([string]$Projeto, $Plano) {
    if ($Plano.Copias.Count -eq 0 -and $Plano.Exclusoes.Count -eq 0) {
        Write-Host 'Nenhum dado a resetar.' -ForegroundColor Yellow
        return
    }

    $temporaria = Join-Path $Projeto ('.dataworld_reset_' + [guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($temporaria)
    $copiados = New-Object 'System.Collections.Generic.List[string]'
    $movidos = New-Object 'System.Collections.Generic.List[object]'
    $criouEntrada = $false

    try {
        if ($Plano.Copias.Count -gt 0 -and -not [IO.Directory]::Exists($Plano.Entrada)) {
            $null = [IO.Directory]::CreateDirectory($Plano.Entrada)
            $criouEntrada = $true
        }
        foreach ($item in $Plano.Copias) {
            $origem = [IO.File]::OpenRead($item.Origem)
            try {
                $destino = [IO.File]::Open($item.Destino, [IO.FileMode]::CreateNew)
                try {
                    $copiados.Add($item.Destino)
                    $origem.CopyTo($destino)
                    $destino.Flush($true)
                }
                finally { $destino.Dispose() }
            }
            finally { $origem.Dispose() }

            if ((Get-FileHash -LiteralPath $item.Origem -Algorithm SHA256).Hash -ne
                (Get-FileHash -LiteralPath $item.Destino -Algorithm SHA256).Hash) {
                throw "Falha na verificacao SHA-256: $($item.Destino)"
            }
        }

        # Retira os itens dos caminhos ativos. Se uma movimentacao falhar,
        # devolve os itens ja movidos antes de apagar qualquer dado gerado.
        foreach ($item in $Plano.Exclusoes) {
            $destino = Join-Path $temporaria ([string]$movidos.Count)
            Mover-ItemLocal $item.Caminho $destino $item.Pasta
            $movidos.Add([pscustomobject]@{ Origem = $item.Caminho; Temporario = $destino; Pasta = $item.Pasta })
        }
    }
    catch {
        $falha = $_
        try {
            for ($i = $movidos.Count - 1; $i -ge 0; $i--) {
                $item = $movidos[$i]
                Mover-ItemLocal $item.Temporario $item.Origem $item.Pasta
            }
            foreach ($arquivo in $copiados) { [IO.File]::Delete($arquivo) }
            if ($criouEntrada) { [IO.Directory]::Delete($Plano.Entrada) }
            [IO.Directory]::Delete($temporaria)
        }
        catch {
            throw "Recuperacao parcial em '$temporaria'. Verifique tambem '$($Plano.Entrada)'. $($_.Exception.Message)"
        }
        throw $falha
    }

    try {
        Remove-Item -LiteralPath $temporaria -Recurse -Force
    }
    catch {
        throw "Dados retirados dos caminhos ativos. Limpeza parcial em '$temporaria'. $($_.Exception.Message)"
    }
    Write-Host ''
    Write-Host '========================================' -ForegroundColor Green
    Write-Host "PASSOU: Reset concluido. $($copiados.Count) arquivo(s) devolvido(s) a entrada." -ForegroundColor Green
    Write-Host '========================================' -ForegroundColor Green
}

# ========================================
# SELECAO, PREVIA E CONFIRMACAO
# ========================================

Write-Host ''
Write-Host '========================================' -ForegroundColor Cyan
Write-Host ' DATA WORLD - FULL RESET LOCAL' -ForegroundColor Cyan
Write-Host '========================================' -ForegroundColor Cyan
Write-Host ''
Write-Host 'Script devloped by Andre Holanda' -ForegroundColor Cyan
Write-Host 'IA was used to assist in the development of this script.' -ForegroundColor Cyan
Write-Host ("Execution start: " + [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')) -ForegroundColor Cyan
Write-Host ''

try {
    $raiz = Get-Item -LiteralPath $RaizPortfolio -Force
    if (-not $raiz.PSIsContainer -or (Testar-Link $raiz)) { throw "Raiz invalida: $RaizPortfolio" }

    $projetos = @(Get-ChildItem -LiteralPath $raiz.FullName -Directory -Force |
        Where-Object { $_.Name -notlike '.*' -and -not (Testar-Link $_) } | Sort-Object Name)
    if ($projetos.Count -eq 0) {
        Write-Host 'Nenhuma pasta de projeto encontrada.' -ForegroundColor Yellow
        exit 0
    }

    Write-Host "Projetos em $($raiz.FullName)"
    Write-Host '========================================'
    Write-Host ''
    for ($i = 0; $i -lt $projetos.Count; $i++) {
        Write-Host ('[{0:D2}] {1}' -f ($i + 1), $projetos[$i].Name)
    }
    Write-Host '[00] Cancelar'
    Write-Host ''
    Write-Host '========================================'
    Write-Host ''
    while ($true) {
        $escolha = (Read-Host '>>> Selecione o numero do projeto: ').Trim()
        $numero = 0
        if ([int]::TryParse($escolha, [ref]$numero) -and $numero -ge 0 -and $numero -le $projetos.Count) { break }
        Write-Host ''
        Write-Host '========================================' -ForegroundColor Yellow
        Write-Host 'Selecao invalida.' -ForegroundColor Yellow
        Write-Host '========================================' -ForegroundColor Yellow
    }
    if ($numero -eq 0) {
        Write-Host ''
        Write-Host '========================================' -ForegroundColor Yellow
        Write-Host 'CANCELADO: nenhum reset realizado.' -ForegroundColor Yellow
        Write-Host '========================================' -ForegroundColor Yellow
        exit 0
    }

    $projeto = $projetos[$numero - 1]
    $plano = Criar-Plano $projeto.FullName
    $assinatura = ConvertTo-Json -InputObject $plano -Depth 5 -Compress
    Write-Host ''
    Write-Host "Projeto selecionado: $($projeto.FullName)" -ForegroundColor Cyan
    foreach ($item in $plano.Copias) { Write-Host "RESTAURAR: $($item.Origem) -> $($item.Destino)" }
    foreach ($item in $plano.Exclusoes) { Write-Host "EXCLUIR: $($item.Caminho)" }
    Write-Host 'Pause a ingestao e os demais processos de escrita antes de confirmar.' -ForegroundColor Yellow
    Write-Host ''

    $confirmacao = (Read-Host "Confirmar full reset do ambiente de dados de '$($projeto.Name)'? (Y/N)").Trim()
    if ($confirmacao -notin @('y')) {
        Write-Host ''
        Write-Host 'CANCELADO: nenhum reset realizado.' -ForegroundColor Yellow
        Write-Host ''
        exit 0
    }

    if (Testar-Link (Get-Item -LiteralPath $projeto.FullName -Force)) {
        throw 'O projeto mudou desde a previa. Execute novamente.'
    }
    $planoAtual = Criar-Plano $projeto.FullName
    if ((ConvertTo-Json -InputObject $planoAtual -Depth 5 -Compress) -cne $assinatura) {
        throw 'O escopo mudou desde a previa. Execute novamente.'
    }
    Executar-Reset $projeto.FullName $planoAtual
}
catch {
    Write-Host '========================================' -ForegroundColor Red
    Write-Host "FALHOU: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '========================================' -ForegroundColor Red
    exit 1
}
