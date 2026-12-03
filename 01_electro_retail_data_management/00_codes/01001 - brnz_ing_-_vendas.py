"""Ingestão Bronze de arquivos CSV e Excel no Electro Retail.

Salve em 00_codes/ e ajuste somente o bloco de configuração por fonte.
Execute com Python 3.12: python 00_codes/bronze_ingestion_v0104.py
O caminho do case é resolvido a partir deste arquivo.
"""

# ============================================================================
# 1. IMPORTS
# ============================================================================
import csv
import hashlib
import json
import os
from io import BytesIO, TextIOWrapper
import re
import shutil
import sys
import textwrap
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pandas as pd
import pyarrow as pa
from deltalake import CommitProperties, DeltaTable, write_deltalake

# ============================================================================
# 2. EDITABLE VARIABLES (PER-SOURCE CONFIGURATION)
# ============================================================================
CASE_ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = Path("03_input_files")  # Relativo ao case ou caminho absoluto.
FILE_NAME_REGEX = r".*vendas_itens_.*"  # Regex do nome sem a extensão (fullmatch).
FILE_EXTENSION = ".csv"  # .csv, .xlsx ou .xlsm
BRONZE_DATASET = "vendas"  # Use outro nome para um contrato Delta distinto.

# Ordem de saída da tabela Delta. O arquivo pode ter as colunas em outra ordem.
REQUIRED_COLUMNS = [
    "sistema_origem", "escopo_origem", "codigo_venda", "id_item_origem",
    "sku", "codigo_canal", "codigo_cliente", "matricula",
    "vendido_em", "data_comercial", "quantidade", "preco_unitario",
    "valor_bruto", "valor_desconto", "status", "atualizado_em_origem",
]
ALLOW_EXTRA_COLUMNS = False  # Se True, colunas extras são aceitas e descartadas.

CSV_SEPARATOR = ";"
CSV_ENCODING = "utf-8-sig"
EXCEL_SHEETS = ("Vendas",)  # Nomes exatos das abas de leitura.
ALLOW_EXTRA_SHEETS = False  # Se True, abas extras são ignoradas.

# ============================================================================
# 3. CONSTANTS (DO NOT MODIFY)
# ============================================================================
PIPELINE_NAME = "BRONZE INGESTION"
VERSION = "v0104"
UTC = timezone.utc
RUN_ID = uuid4().hex
INPUT_DIR = CASE_ROOT / INPUT_PATH
BRONZE_DIR = CASE_ROOT / "04_lakehouse" / "01_bronze"
DATASET_DIR = BRONZE_DIR / BRONZE_DATASET
LOGS_DIR = DATASET_DIR / "logs"
DELTA_DIR = DATASET_DIR / "delta_table"
ARCHIVE_DIR = DATASET_DIR / "archive"
LEDGER_PATH = LOGS_DIR / f"bronze_manifest_{BRONZE_DATASET}.json"
RUN_LOG_PATH = LOGS_DIR / f"bronze_{BRONZE_DATASET}_{RUN_ID}.json"
LOCK_PATH = LOGS_DIR / f"bronze_{BRONZE_DATASET}.lock"
METADATA_COLUMNS = [
    "_ingested_at_utc", "_source_file", "_source_sha256",
    "_source_sheet", "_source_row_number", "_run_id",
    "_ingestion_id", "_pipeline_version",
]


def utc_now():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def atomic_json(path, obj):
    """Grava JSON com substituicao atomica no mesmo filesystem."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as stream:
            json.dump(obj, stream, indent=2, ensure_ascii=False, default=str)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


TABLE_COLUMNS = [
    ("ETAPA", 15),
    ("INICIO_UTC", 20),
    ("FIM_UTC", 20),
    ("DURATION_SEC", 13),
    ("DURATION_HHMMSS", 17),
    ("DESCRIÇÃO", 76),
    ("STATUS", 9),
]
TABLE_WIDTH = sum(width for _, width in TABLE_COLUMNS) + 3 * len(TABLE_COLUMNS) + 1


def table_border():
    return "+" + "+".join("-" * (width + 2) for _, width in TABLE_COLUMNS) + "+"


def table_row(values):
    cells = []
    for (header, width), value in zip(TABLE_COLUMNS, values):
        field = str(value).replace("\n", " ")
        if len(field) > width:
            field = textwrap.shorten(field, width=width, placeholder="...")
        cells.append(f" {field:<{width}} ")
    return "|" + "|".join(cells) + "|"


def duration_hhmmss(seconds):
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def bytes_human(n):
    amount = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if amount < 1024 or unit == "TiB":
            return f"{amount:.2f} {unit}" if unit != "B" else f"{int(amount)} B"
        amount /= 1024


def delta_size_bytes(directory):
    if not directory.exists():
        return 0
    return sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())


class Audit:
    def __init__(self):
        self.start = utc_now()
        self.clock_started = time.perf_counter()
        self.events = []
        self.stats = {
            "found": 0,
            "ingested": 0,
            "skipped": 0,
            "failed": 0,
            "invalid": 0,
            "rows_written": 0,
            "bytes_discovered": 0,
            "bytes_read": 0,
            "bytes_validated": 0,
            "bytes_invalid": 0,
            "bytes_archived": 0,
            "bytes_delta_written_estimated": 0,
        }
        self.payload = {
            "pipeline": PIPELINE_NAME,
            "version": VERSION,
            "run_id": RUN_ID,
            "dataset": BRONZE_DATASET,
            "started_at_utc": self.start,
            "finished_at_utc": None,
            "duration_sec": None,
            "duration_hhmmss": None,
            "status": "RUNNING",
            "source_pattern": f"{FILE_NAME_REGEX} (stem) + {FILE_EXTENSION}",
            "governance_columns": METADATA_COLUMNS,
            "delta_table": str(DELTA_DIR),
            "events": self.events,
            "stats": self.stats,
        }
        self.persist()

    def persist(self):
        atomic_json(RUN_LOG_PATH, self.payload)

    def event(self, stage, start, status, description, source=None, details=None,
              elapsed=0.0, metrics=None):
        end = utc_now()
        if status not in ("SUCCESS", "FAILURE"):
            raise ValueError(f"Unsupported audit status: {status}")
        metrics = metrics or {}
        item = {
            "step": stage,
            "started_at_utc": start,
            "finished_at_utc": end,
            "duration_sec": round(elapsed, 3),
            "duration_hhmmss": duration_hhmmss(elapsed),
            "status": status,
            "description": description,
            "source": source,
            "metrics_bytes": metrics,
        }
        if details is not None:
            item["details"] = details
        self.events.append(item)
        self.persist()
        shown_description = description
        display_metrics = [
            ("read_bytes", "read"),
            ("validated_bytes", "validated"),
            ("invalid_bytes", "invalid"),
            ("archived_bytes", "archived"),
            ("discovered_bytes", "found"),
            ("delta_directory_growth_bytes", "delta"),
        ]
        for field, label in display_metrics:
            if field in metrics:
                shown_description = (
                    f"{label}={bytes_human(metrics[field])} | {description}"
                )
                break
        print(table_row([
            stage, start, end, f"{elapsed:.3f}",
            duration_hhmmss(elapsed), shown_description, status,
        ]), flush=True)

    @contextmanager
    def stage(self, name, description, source=None):
        begin = utc_now()
        tick = time.perf_counter()
        metrics = {}
        try:
            yield metrics
        except Exception as exc:
            self.event(
                name, begin, "FAILURE", f"{description}: {exc}", source,
                {"exception": type(exc).__name__},
                elapsed=time.perf_counter() - tick,
                metrics=metrics,
            )
            raise
        else:
            self.event(
                name, begin, "SUCCESS", description, source,
                elapsed=time.perf_counter() - tick,
                metrics=metrics,
            )

    def finish(self):
        duration = time.perf_counter() - self.clock_started
        self.payload["finished_at_utc"] = utc_now()
        self.payload["duration_sec"] = round(duration, 3)
        self.payload["duration_hhmmss"] = duration_hhmmss(duration)
        self.payload["status"] = "FAILURE" if self.stats["failed"] else "SUCCESS"
        self.persist()


def print_header():
    print("=" * TABLE_WIDTH)
    print(PIPELINE_NAME)
    print(VERSION)
    print(f"RUN ID: {RUN_ID}")
    print("=" * TABLE_WIDTH)
    print(table_border())
    print(table_row([header for header, _ in TABLE_COLUMNS]))
    print(table_border())


def print_summary(audit):
    s = audit.stats
    print(table_border())
    print("\n" + "=" * 78)
    print("EXECUTION SUMMARY")
    print("=" * 78)
    print(f"STATUS                 : {audit.payload['status']}")
    print(f"START UTC              : {audit.start}")
    print(f"END UTC                : {audit.payload['finished_at_utc']}")
    print(f"DURATION SEC           : {audit.payload['duration_sec']:.3f}")
    print(f"DURATION HH:MM:SS      : {audit.payload['duration_hhmmss']}")
    print("-" * 78)
    print(f"FILES DISCOVERED       : {s['found']}")
    print(f"FILES INGESTED         : {s['ingested']}")
    print(f"FILES SKIPPED          : {s['skipped']}")
    print(f"FILES INVALID          : {s['invalid']}")
    print(f"FILES FAILED           : {s['failed']}")
    print(f"ROWS WRITTEN           : {s['rows_written']:,}")
    print("-" * 78)
    for name, key in [
        ("FILES DISCOVERED SIZE", "bytes_discovered"),
        ("FILES READ SIZE", "bytes_read"),
        ("FILES VALIDATED SIZE", "bytes_validated"),
        ("FILES INVALID SIZE", "bytes_invalid"),
        ("FILES ARCHIVED SIZE", "bytes_archived"),
        ("DELTA STORAGE GROWTH", "bytes_delta_written_estimated"),
    ]:
        n = s[key]
        print(f"{name:<24}: {n:,} bytes ({bytes_human(n)})")
    print("-" * 78)
    print("DELTA STORAGE GROWTH is the observed directory size change, not source bytes.")
    print(f"AUDIT LOG              : {RUN_LOG_PATH}")
    print("=" * 78)


def validate_configuration():
    if FILE_EXTENSION.lower() not in (".csv", ".xlsx", ".xlsm"):
        raise ValueError("FILE_EXTENSION deve ser .csv, .xlsx ou .xlsm")
    if not FILE_NAME_REGEX:
        raise ValueError("Configure FILE_NAME_REGEX")
    pattern = re.compile(FILE_NAME_REGEX)
    if not REQUIRED_COLUMNS or len(REQUIRED_COLUMNS) != len(set(REQUIRED_COLUMNS)):
        raise ValueError("REQUIRED_COLUMNS deve conter nomes únicos")
    if any(not col.strip() or col in METADATA_COLUMNS for col in REQUIRED_COLUMNS):
        raise ValueError("Nome de coluna vazio ou reservado em REQUIRED_COLUMNS")
    if FILE_EXTENSION.lower() == ".csv" and len(CSV_SEPARATOR) != 1:
        raise ValueError("CSV_SEPARATOR deve ter um caractere")
    if FILE_EXTENSION.lower() != ".csv" and (
        not EXCEL_SHEETS
        or any(not name.strip() for name in EXCEL_SHEETS)
        or len(set(EXCEL_SHEETS)) != len(EXCEL_SHEETS)
    ):
        raise ValueError("EXCEL_SHEETS deve conter nomes de abas únicos e não vazios")
    if not INPUT_DIR.is_dir():
        raise FileNotFoundError(f"Pasta de entrada indisponível: {INPUT_DIR}")
    return pattern


def discover_files(pattern):
    return sorted(
        path for path in INPUT_DIR.iterdir()
        if path.is_file()
        and not path.is_symlink()
        and path.suffix.lower() == FILE_EXTENSION.lower()
        and pattern.fullmatch(path.stem)
    )


def check_columns(columns, context):
    if any(not isinstance(name, str) or not name.strip() for name in columns):
        raise ValueError(f"{context}: cabeçalho com nome vazio ou não textual")
    if len(set(columns)) != len(columns):
        raise ValueError(f"{context}: cabeçalho com colunas duplicadas")
    missing = [name for name in REQUIRED_COLUMNS if name not in columns]
    extra = [name for name in columns if name not in REQUIRED_COLUMNS]
    if missing or (extra and not ALLOW_EXTRA_COLUMNS):
        raise ValueError(f"{context}: colunas ausentes={missing}, extras={extra}")


def read_csv(content, context):
    with TextIOWrapper(BytesIO(content), encoding=CSV_ENCODING, newline="") as stream:
        reader = csv.reader(stream, delimiter=CSV_SEPARATOR, strict=True)
        columns = next(reader, [])
        check_columns(columns, context)
        rows = []
        row_numbers = []
        while True:
            start_line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row:
                continue
            if len(row) != len(columns):
                raise ValueError(
                    f"{context}: linha {start_line} tem {len(row)} campos, "
                    f"esperados {len(columns)}"
                )
            rows.append(row)
            row_numbers.append(start_line)
    return pd.DataFrame(rows, columns=columns, dtype="string"), row_numbers


def collect_and_validate(path, content):
    parts = []
    if path.suffix.lower() == ".csv":
        frame, row_numbers = read_csv(content, path.name)
        parts.append(("", frame, row_numbers))
    else:
        with pd.ExcelFile(BytesIO(content), engine="openpyxl") as book:
            missing = [name for name in EXCEL_SHEETS if name not in book.sheet_names]
            extra = [name for name in book.sheet_names if name not in EXCEL_SHEETS]
            if missing or (extra and not ALLOW_EXTRA_SHEETS):
                raise ValueError(f"{path.name}: abas ausentes={missing}, extras={extra}")

            for sheet in EXCEL_SHEETS:
                raw = book.parse(sheet, header=None, dtype=str, keep_default_na=False)
                if raw.empty:
                    raise ValueError(f"{path.name}/{sheet}: aba vazia")
                columns = raw.iloc[0].tolist()
                check_columns(columns, f"{path.name}/{sheet}")
                frame = raw.iloc[1:].copy()
                frame.columns = columns
                parts.append((sheet, frame, range(2, len(frame) + 2)))

    result = []
    column_counts = {}
    for sheet, source, row_numbers in parts:
        if source.empty:
            raise ValueError(f"{path.name}/{sheet}: sem registros")
        column_counts[sheet] = len(source.columns)
        frame = source[REQUIRED_COLUMNS].copy().fillna("").astype("string")
        frame["_source_sheet"] = sheet
        frame["_source_row_number"] = row_numbers
        result.append(frame)
    return result, column_counts[""] if "" in column_counts else column_counts


def append_delta(frames, path, file_hash, ingestion_id, size_bytes, source_columns):
    timestamp = utc_now()
    assembled = []
    for frame in frames:
        frame = frame.copy()
        frame["_source_file"] = path.name
        frame["_source_sha256"] = file_hash
        frame["_ingested_at_utc"] = timestamp
        frame["_run_id"] = RUN_ID
        frame["_ingestion_id"] = ingestion_id
        frame["_pipeline_version"] = VERSION
        assembled.append(frame)
    df = pd.concat(assembled, ignore_index=True)
    # Deterministic schema across CSV and Excel ingestion runs.
    # Governed metadata fields make selective recovery by _ingestion_id possible.
    strings = REQUIRED_COLUMNS + [
        "_ingested_at_utc", "_source_file", "_source_sha256", "_source_sheet",
        "_run_id", "_ingestion_id", "_pipeline_version"
    ]
    columns = {col: pa.array(df[col].astype(str).tolist(), type=pa.string()) for col in strings}
    columns["_source_row_number"] = pa.array(
        df["_source_row_number"].tolist(), type=pa.int64()
    )
    arrow = pa.table(columns)
    metadata = {
        "ingested_at_utc": timestamp,
        "ingestion_id": ingestion_id,
        "run_id": RUN_ID,
        "pipeline_version": VERSION,
        "source_file": path.name,
        "source_sha256": file_hash,
        "rows_imported": len(df),
        "source_columns": source_columns,
        "source_size_bytes": size_bytes,
    }
    audit_json = json.dumps(metadata, ensure_ascii=False)
    write_deltalake(
        str(DELTA_DIR), arrow, mode="append",
        commit_properties=CommitProperties(custom_metadata={"bronze_audit": audit_json}),
    )
    table = DeltaTable(str(DELTA_DIR))
    delta_version = next(
        commit["version"] for commit in table.history()
        if commit.get("bronze_audit") == audit_json
    )
    return {
        "rows": len(df),
        "delta_version": delta_version,
        "source_columns": source_columns,
        "ingestion_id": ingestion_id,
        "pipeline_version": VERSION,
    }


def archive_file(source):
    archive_target = ARCHIVE_DIR / source.name
    if archive_target.exists():
        raise FileExistsError(f"Archive target already exists: {archive_target}")
    # Keep Landing source until Delta write and manifest confirmation.
    shutil.move(str(source), str(archive_target))
    return archive_target


@contextmanager
def single_run_lock():
    try:
        fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise RuntimeError(
            f"Concurrent run blocked: {LOCK_PATH}. "
            "If stale, investigate before removing the lock."
        ) from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"run_id": RUN_ID, "started_at_utc": utc_now(), "pid": os.getpid()}))
        yield
    finally:
        LOCK_PATH.unlink(missing_ok=True)


def process_one(path, ledger, audit):
    source = path.name
    size_bytes = 0
    file_hash = None
    phase = "HASH"
    try:
        with audit.stage("HASH", f"Calculate SHA-256: {source}", source) as m:
            content = path.read_bytes()
            size_bytes = len(content)
            file_hash = hashlib.sha256(content).hexdigest()
            audit.stats["bytes_read"] += size_bytes
            m["read_bytes"] = size_bytes

        phase = "MANIFEST_CHECK"
        entry = ledger.get(file_hash)
        if entry:
            state = entry.get("status")
            if state == "ARCHIVED":
                audit.stats["skipped"] += 1
                audit.event("DUPLICATE", utc_now(), "SUCCESS",
                            f"Skipped previously ingested file: {source}", source,
                            metrics={"skipped_bytes": size_bytes})
                return
            if state == "WRITTEN":
                phase = "ARCHIVE"
                with audit.stage("ARCHIVE", f"Resume archive after Delta write: {source}", source) as m:
                    archive_file(path)
                    entry["status"] = "ARCHIVED"
                    entry["archived_at_utc"] = utc_now()
                    atomic_json(LEDGER_PATH, ledger)
                    audit.stats["bytes_archived"] += size_bytes
                    m["archived_bytes"] = size_bytes
                audit.stats["skipped"] += 1
                return
            raise RuntimeError(
                f"SHA-256 has pending state {state!r}. Check Delta transaction "
                "and manifest before retrying this file."
            )

        if (ARCHIVE_DIR / path.name).exists():
            raise FileExistsError(f"Archive target already exists: {path.name}")

        phase = "VALIDATE"
        with audit.stage("VALIDATE", f"Validate CSV/Excel layout: {source}", source) as m:
            try:
                frames, source_columns = collect_and_validate(path, content)
            except Exception:
                audit.stats["invalid"] += 1
                audit.stats["bytes_invalid"] += size_bytes
                m["invalid_bytes"] = size_bytes
                raise
            row_count = sum(len(f) for f in frames)
            audit.stats["bytes_validated"] += size_bytes
            m["validated_bytes"] = size_bytes
            m["validated_rows"] = row_count

        # Write-ahead manifest: never blindly append after interrupted Delta writes.
        # One ingestion ID per file, distinct from the run ID (one run may ingest many files).
        # Store it BEFORE the Delta write so an interrupted run can be investigated.
        ingestion_id = uuid4().hex
        ledger[file_hash] = {
            "ingestion_id": ingestion_id,
            "pipeline_version": VERSION,
            "source_file": source,
            "source_size_bytes": size_bytes,
            "sha256": file_hash,
            "status": "WRITING",
            "rows_expected": row_count,
            "run_id": RUN_ID,
            "updated_at_utc": utc_now(),
        }
        atomic_json(LEDGER_PATH, ledger)

        phase = "DELTA_WRITE"
        with audit.stage("DELTA_WRITE", f"Append {row_count} records to Delta: {source}", source) as m:
            before_size = delta_size_bytes(DELTA_DIR)
            details = append_delta(frames, path, file_hash, ingestion_id, size_bytes, source_columns)
            after_size = delta_size_bytes(DELTA_DIR)
            growth = max(0, after_size - before_size)
            m["delta_directory_growth_bytes"] = growth
            m["delta_directory_bytes_after"] = after_size
            m["rows_written"] = row_count
            audit.stats["bytes_delta_written_estimated"] += growth
            audit.stats["rows_written"] += row_count
            ledger[file_hash].update(details)
            ledger[file_hash]["status"] = "WRITTEN"
            ledger[file_hash]["updated_at_utc"] = utc_now()
            atomic_json(LEDGER_PATH, ledger)

        phase = "ARCHIVE"
        with audit.stage("ARCHIVE", f"Archive validated source: {source}", source) as m:
            archive_file(path)
            ledger[file_hash]["status"] = "ARCHIVED"
            ledger[file_hash]["archived_at_utc"] = utc_now()
            atomic_json(LEDGER_PATH, ledger)
            audit.stats["bytes_archived"] += size_bytes
            m["archived_bytes"] = size_bytes

        audit.stats["ingested"] += 1
        audit.event(
            "FILE_DONE", utc_now(), "SUCCESS",
            f"{source}: {row_count} records, Delta v{details['delta_version']}, ingestion={ingestion_id}",
            source, details={**details, "source_size_bytes": size_bytes},
        )

    except Exception as exc:
        audit.stats["failed"] += 1
        audit.event(
            "FILE_FAILED", utc_now(), "FAILURE", f"{source}: {exc}", source,
            details={"exception": type(exc).__name__, "sha256": file_hash,
                     "phase": phase, "source_size_bytes": size_bytes},
        )


def main():
    if not BRONZE_DATASET.isidentifier():
        print("BRONZE_DATASET deve ser um identificador simples", file=sys.stderr)
        return 1
    print_header()
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    audit = Audit()
    try:
        with single_run_lock():
            with audit.stage("CONFIG", "Verify settings and directories"):
                pattern = validate_configuration()
                ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
            with audit.stage("DISCOVER", "Find matching files in input directory") as m:
                files = discover_files(pattern)
                audit.stats["found"] = len(files)
                total_bytes = sum(p.stat().st_size for p in files)
                audit.stats["bytes_discovered"] = total_bytes
                m["discovered_files"] = len(files)
                m["discovered_bytes"] = total_bytes
            with audit.stage("MANIFEST", "Load SHA-256 ingestion manifest"):
                ledger = read_json(LEDGER_PATH, {})
                if not isinstance(ledger, dict):
                    raise ValueError("Invalid manifest: expected a JSON object")
            if not files:
                audit.event("NO_FILES", utc_now(), "SUCCESS",
                            "No matching files found in Landing")
            for source in files:
                process_one(source, ledger, audit)
    except Exception as exc:
        audit.stats["failed"] += 1
        audit.event("FATAL", utc_now(), "FAILURE", str(exc),
                    details={"traceback": traceback.format_exc()})
    finally:
        audit.finish()
        print_summary(audit)
    return 1 if audit.stats["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
