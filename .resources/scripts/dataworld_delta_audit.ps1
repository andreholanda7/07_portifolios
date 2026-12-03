# Data World - Auditoria da tabela Delta Bronze
# Windows PowerShell 5.1+ | Timestamp UTC | Python do ambiente Bronze
# Uso: .\dataworld_delta_audit.ps1 [-Dataset vendas_itens] [-Limite 10]

param(
    [ValidatePattern('^[A-Za-z_][A-Za-z0-9_]*$')]
    [string]$Dataset = 'vendas_itens',

    [ValidateRange(1, 2147483647)]
    [int]$Limite
)

$ErrorActionPreference = 'Stop'

# ========================================
# CONFIGURACAO E CABECALHO
# ========================================

$raizCase = Split-Path -Parent $PSScriptRoot
$tabela = Join-Path $raizCase "04_lakehouse/01_bronze/$Dataset/delta_table"

Write-Host ''
Write-Host '========================================' -ForegroundColor Cyan
Write-Host ' DATA WORLD - AUDITORIA DELTA BRONZE' -ForegroundColor Cyan
Write-Host '========================================' -ForegroundColor Cyan
Write-Host ('UTC: ' + [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ'))
Write-Host "Tabela: $tabela"
Write-Host ''

# ========================================
# LEITURA DO HISTORICO DELTA
# ========================================

$auditoria = @'
"""Audita commits Delta de uma tabela Bronze, em modo somente leitura."""

import argparse
from collections import Counter
import json
import sys

from deltalake import DeltaTable


DETAILS_KEYS = ("INGESTION_ID", "RUN_ID", "PIPELINE_VERSION", "SOURCE_SHA256")
SOURCE_COLUMNS = ("_ingested_at_utc", *("_" + key.lower() for key in DETAILS_KEYS))


def ingestion_counts(table_uri, version):
    if version == -1:
        return Counter()

    snapshot = DeltaTable(table_uri, version=version)
    schema_columns = {field.name for field in snapshot.schema().fields}
    missing = set(SOURCE_COLUMNS) - schema_columns
    if missing:
        raise ValueError("Colunas ausentes: " + ", ".join(sorted(missing)))

    data = snapshot.to_pyarrow_table(columns=list(SOURCE_COLUMNS), engine="datafusion")
    counts = Counter()
    for batch in data.to_batches():
        columns = [batch.column(index).to_pylist() for index in range(batch.num_columns)]
        counts.update(zip(*columns))
    return counts


def audit_rows(table_uri, limit):
    table = DeltaTable(table_uri)
    history = sorted(table.history(limit), key=lambda commit: commit["version"])
    rows = []
    unavailable = False
    last_version = None
    last_counts = None

    for commit in history:
        version = commit["version"]
        operation = commit.get("operation", "DESCONHECIDA")
        mode = (commit.get("operationParameters") or {}).get("mode")
        ingestions = []
        if "bronze_audit" in commit:
            try:
                metadata = json.loads(commit["bronze_audit"])
                details = {key: metadata[key.lower()] for key in DETAILS_KEYS}
                details["SOURCE_FILE"] = metadata["source_file"]
                details["SOURCE_COLUMNS"] = metadata["source_columns"]
                ingestions.append((
                    metadata["ingested_at_utc"], details,
                    metadata["rows_imported"], metadata["source_size_bytes"],
                ))
            except (TypeError, ValueError, KeyError) as error:
                unavailable = True
                print(f"Versão {version}: metadados inválidos ({error}).", file=sys.stderr)
        elif operation == "WRITE" and str(mode).lower() == "append":
            try:
                previous = (
                    last_counts
                    if last_version == version - 1
                    else ingestion_counts(table_uri, version - 1)
                )
                current = ingestion_counts(table_uri, version)
                last_version, last_counts = version, current
                added = current - previous
                for key in sorted(added, key=str):
                    timestamp, *values = key
                    if timestamp is None or any(value is None for value in values):
                        unavailable = True
                        print(f"Versão {version}: metadados de ingestão incompletos.", file=sys.stderr)
                    details = dict(zip(DETAILS_KEYS, values))
                    details["SOURCE_COLUMNS"] = None
                    ingestions.append((timestamp, details, added[key], None))
            except Exception as error:
                unavailable = True
                print(f"Versão {version}: detalhes indisponíveis ({error}).", file=sys.stderr)

        if not ingestions:
            ingestions.append((None, dict.fromkeys((*DETAILS_KEYS, "SOURCE_COLUMNS")), None, None))

        for timestamp, details, row_count, size_bytes in ingestions:
            if hasattr(timestamp, "isoformat"):
                timestamp = timestamp.isoformat()
            rows.append((
                str(version),
                str(timestamp) if timestamp is not None else "—",
                operation,
                str(row_count) if row_count is not None else "—",
                str(size_bytes) if size_bytes is not None else "—",
                json.dumps(details, ensure_ascii=False, default=str),
            ))

    rows.sort(key=lambda row: int(row[0]), reverse=True)
    return rows, unavailable


def print_table(rows):
    headers = ("VERSÃO", "INGESTED_AT_UTC", "OPERATION", "ROWS_IMPORTED", "SOURCE_SIZE_BYTES", "DETAILS")
    widths = [max(map(len, column)) for column in zip(headers, *rows)]
    print(" | ".join(value.ljust(width) for value, width in zip(headers, widths)).rstrip())
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(value.ljust(width) for value, width in zip(row, widths)).rstrip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tabela", help="Pasta com _delta_log.")
    parser.add_argument("--limit", type=int, help="Quantidade máxima de commits recentes.")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit deve ser maior que zero.")

    try:
        rows, unavailable = audit_rows(args.tabela, args.limit)
    except Exception as error:
        print(f"Falha ao consultar o histórico Delta: {error}", file=sys.stderr)
        return 1

    print_table(rows)
    return 1 if unavailable else 0


if __name__ == "__main__":
    sys.exit(main())
'@

try {
    if (-not (Test-Path -LiteralPath (Join-Path $tabela '_delta_log') -PathType Container)) {
        throw "Tabela Delta nao encontrada: $tabela"
    }

    $python = (Get-Command python -CommandType Application).Source
    $argumentos = @('-', $tabela)
    if ($PSBoundParameters.ContainsKey('Limite')) {
        $argumentos += @('--limit', [string]$Limite)
    }

    # Transporta o codigo em ASCII para manter os acentos no Windows PowerShell 5.1.
    $bytes = [Text.Encoding]::UTF8.GetBytes($auditoria)
    $base64 = [Convert]::ToBase64String($bytes)
    $bootstrap = "import base64; exec(compile(base64.b64decode('$base64'), '<delta-audit>', 'exec'))"
    $bootstrap | & $python -X utf8 @argumentos
    if ($LASTEXITCODE -ne 0) {
        throw "Auditoria incompleta ou consulta sem sucesso (codigo $LASTEXITCODE). Confira os detalhes acima e as dependencias do venv."
    }

    Write-Host ''
    Write-Host 'PASSOU: Auditoria concluida.' -ForegroundColor Green
}
catch {
    Write-Host "FALHOU: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
