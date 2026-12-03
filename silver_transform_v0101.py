"""Electro Retail | Bronze Delta -> Silver Delta | Python 3.12."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import sys
import textwrap
from time import perf_counter
from uuid import uuid4

from deltalake import CommitProperties, DeltaTable, write_deltalake
import pyarrow as pa

# ============================================================================
# CONFIGURAÇÃO EDITÁVEL POR FONTE
# ============================================================================

CASE_ROOT = Path(__file__).resolve().parent.parent
BRONZE_PATH = Path("04_lakehouse/01_bronze/vendas_itens/delta_table")
SILVER_PATH = Path("04_lakehouse/02_silver/vendas_itens")
MODO_EXECUCAO = "incremental"  # incremental, reconstruir ou lotes (com IDs na CLI)
RULE_VERSION = "v0100"  # Atualize se mudar regras ou filtros de negócio.
STATUS_EXCLUIDOS = ()  # Status canônicos a excluir, por exemplo ("cancelada",).
SCRIPT_VERSION = "v0101"

# Esquerda: campo do contrato Silver. Direita: coluna da Bronze.
COLUMN_MAP = {
    "sistema_origem": "sistema_origem", "escopo_origem": "escopo_origem",
    "codigo_venda": "codigo_venda", "id_item_origem": "id_item_origem",
    "sku": "sku", "codigo_canal": "codigo_canal", "codigo_cliente": "codigo_cliente",
    "matricula": "matricula", "vendido_em": "vendido_em",
    "data_comercial": "data_comercial", "quantidade": "quantidade",
    "preco_unitario": "preco_unitario", "valor_bruto": "valor_bruto",
    "valor_desconto": "valor_desconto", "status": "status",
    "atualizado_em_origem": "atualizado_em_origem",
}
BUSINESS_KEY = ("sistema_origem", "escopo_origem", "codigo_venda", "id_item_origem")
OPTIONAL = ("codigo_cliente", "matricula")
UPDATE_FIELD = "atualizado_em_origem"
DATE_FORMAT = "%Y-%m-%d"
TIMESTAMP_FORMAT = None  # None = ISO 8601. Formatos personalizados devem incluir %z.
DECIMAL_SEPARATOR = ","
GROSS_TOLERANCE = Decimal("0.00")
STATUS_MAP = {"concluida": "concluida", "cancelada": "cancelada", "devolvida": "devolvida"}
CHANNEL_MAP = {"loja_fisica": "loja_fisica", "ecommerce_proprio": "ecommerce_proprio"}

# ============================================================================
# CONTRATO E VALIDAÇÃO
# ============================================================================

MONEY_SCALES = {"preco_unitario": 4, "valor_bruto": 2, "valor_desconto": 2}
TRACE = ("_ingestion_id", "_source_file", "_source_sha256", "_source_sheet",
         "_source_row_number", "_run_id", "_pipeline_version", "_ingested_at_utc")
TYPES = {
    "vendido_em": pa.timestamp("us", tz="UTC"),
    "atualizado_em_origem": pa.timestamp("us", tz="UTC"),
    "data_comercial": pa.date32(), "quantidade": pa.int32(),
    **{name: pa.decimal128(18, scale) for name, scale in MONEY_SCALES.items()},
}
FIELDS = (
    "sistema_origem", "escopo_origem", "codigo_venda", "id_item_origem",
    "sku", "codigo_canal", "codigo_cliente", "matricula", "vendido_em",
    "data_comercial", "quantidade", "preco_unitario", "valor_bruto",
    "valor_desconto", "status", "atualizado_em_origem",
)
SCHEMA = pa.schema([
    *((name, TYPES.get(name, pa.string())) for name in FIELDS),
    *((name, pa.int64() if name == "_source_row_number" else pa.string()) for name in TRACE),
    ("mes_referencia", pa.string()),
    ("_bronze_snapshot_version", pa.int64()), ("_silver_rule_version", pa.string()),
    ("_silver_run_id", pa.string()),
])


class InvalidRow(ValueError):
    def __init__(self, code, field):
        self.code = code
        self.field = field


def validate_config():
    if set(COLUMN_MAP) != set(FIELDS) or len(set(COLUMN_MAP.values())) != len(FIELDS):
        raise ValueError("COLUMN_MAP deve mapear todos os campos do contrato sem repetições.")
    if not set(OPTIONAL) <= set(FIELDS) - set(TYPES) - {"sku", "status", "codigo_canal"}:
        raise ValueError("Somente atributos textuais opcionais são permitidos em OPTIONAL.")
    if (not BUSINESS_KEY or len(set(BUSINESS_KEY)) != len(BUSINESS_KEY)
            or not set(BUSINESS_KEY) <= set(FIELDS) - set(TYPES) - set(OPTIONAL)):
        raise ValueError("A chave de negócio deve usar campos textuais obrigatórios.")
    if UPDATE_FIELD not in ("vendido_em", "atualizado_em_origem"):
        raise ValueError("Configure UPDATE_FIELD com um campo de timestamp.")
    if DECIMAL_SEPARATOR not in (".", ",") or not GROSS_TOLERANCE.is_finite() or GROSS_TOLERANCE < 0:
        raise ValueError("Separador decimal ou tolerância inválidos.")
    if MODO_EXECUCAO not in ("incremental", "reconstruir", "lotes"):
        raise ValueError("MODO_EXECUCAO inválido.")
    if not set(STATUS_EXCLUIDOS) <= set(STATUS_MAP.values()):
        raise ValueError("STATUS_EXCLUIDOS deve conter somente status canônicos.")
    if not STATUS_MAP or not CHANNEL_MAP or not RULE_VERSION or not DATE_FORMAT:
        raise ValueError("Configure versão, formatos e mapas da fonte.")


def timestamp(value, field):
    try:
        parsed = datetime.strptime(value, TIMESTAMP_FORMAT) if TIMESTAMP_FORMAT else datetime.fromisoformat(value)
        if parsed.utcoffset() is None:
            raise ValueError()
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError) as error:
        raise InvalidRow("timestamp_com_fuso_invalido", field) from error


def money(value, field):
    scale = MONEY_SCALES[field]
    if not re.fullmatch(r"[0-9]+(?:" + re.escape(DECIMAL_SEPARATOR) + rf"[0-9]{{1,{scale}}})?", value):
        raise InvalidRow("decimal_invalido", field)
    try:
        result = Decimal(value.replace(DECIMAL_SEPARATOR, ".")).quantize(Decimal(1).scaleb(-scale))
    except InvalidOperation as error:
        raise InvalidRow("decimal_fora_da_precisao", field) from error
    if result >= 10 ** (18 - scale):
        raise InvalidRow("decimal_fora_da_precisao", field)
    return result


def normalize(raw):
    result = {}
    for field in FIELDS:
        value = raw.get(COLUMN_MAP[field])
        value = "" if value is None else str(value).strip()
        if not value and field not in OPTIONAL:
            raise InvalidRow("campo_obrigatorio", field)
        result[field] = value or None

    for field in ("vendido_em", "atualizado_em_origem"):
        result[field] = timestamp(result[field], field)
    if result["atualizado_em_origem"] < result["vendido_em"]:
        raise InvalidRow("atualizacao_anterior_a_venda", "atualizado_em_origem")
    try:
        result["data_comercial"] = datetime.strptime(result["data_comercial"], DATE_FORMAT).date()
    except ValueError as error:
        raise InvalidRow("data_comercial_invalida", "data_comercial") from error
    quantity = result["quantidade"]
    if not re.fullmatch(r"[0-9]+", quantity) or len(quantity.lstrip("0")) > 10:
        raise InvalidRow("quantidade_invalida", "quantidade")
    number = int(quantity.lstrip("0") or "0")
    if not 0 < number <= 2147483647:
        raise InvalidRow("quantidade_invalida", "quantidade")
    result["quantidade"] = number
    for field in MONEY_SCALES:
        result[field] = money(result[field], field)
    if result["valor_desconto"] > result["valor_bruto"]:
        raise InvalidRow("desconto_maior_que_bruto", "valor_desconto")
    if abs(result["preco_unitario"] * number - result["valor_bruto"]) > GROSS_TOLERANCE:
        raise InvalidRow("valor_bruto_divergente", "valor_bruto")
    for field, mapping in (("status", STATUS_MAP), ("codigo_canal", CHANNEL_MAP)):
        mapped = mapping.get(result[field].casefold())
        if not mapped:
            raise InvalidRow("valor_sem_mapeamento", field)
        result[field] = mapped
    return result


# ============================================================================
# CONTROLE DELTA E RECUPERAÇÃO
# ============================================================================

def read_json(path, fallback=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def atomic_json(path, data):
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2, default=str)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def lock(path):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def new_ingestions(bronze, first, last):
    ingestions = {}
    for version in range(first, last + 1):
        path = bronze / "_delta_log" / f"{version:020d}.json"
        if not path.is_file():
            raise ValueError(f"Commit Bronze {version} indisponível. Revise e use reconstruir.")
        info = None
        adds = 0
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                action = json.loads(line)
                if "remove" in action:
                    raise ValueError(f"Commit Bronze {version} remove dados. Reconcilie e use reconstruir.")
                if "commitInfo" in action:
                    info = action["commitInfo"]
                if "add" in action:
                    adds += 1
        if not info or info.get("operation") != "WRITE" or str(info.get("operationParameters", {}).get("mode")).lower() != "append":
            raise ValueError(f"Operação Bronze não incremental em v{version}. Revise e use reconstruir.")
        if not adds:
            continue
        metadata = json.loads(info["bronze_audit"])
        ingestion = metadata["ingestion_id"]
        count = metadata["rows_imported"]
        if not isinstance(ingestion, str) or not ingestion or ingestion in ingestions or type(count) is not int or count < 1:
            raise ValueError(f"Metadados de ingestão inválidos em v{version}.")
        ingestions[ingestion] = count
    return ingestions


def business_key(row):
    return tuple(row[field] for field in BUSINESS_KEY)


def payload(row):
    return tuple(row[field] for field in FIELDS)


def transform(raw_rows, snapshot_version):
    counts = Counter({name: 0 for name in (
        "lidas", "inseridas", "atualizadas", "duplicadas", "antigas", "filtradas", "rejeitadas"
    )})
    groups = defaultdict(list)
    rejected = []

    for raw in raw_rows:
        counts["lidas"] += 1
        try:
            row = normalize(raw)
        except InvalidRow as error:
            reject(rejected, counts, raw, snapshot_version, error.code, error.field)
            continue
        row.update({name: raw[name] for name in TRACE})
        groups[business_key(row)].append(row)

    return groups, rejected, counts


def reject(rejected, counts, row, snapshot_version, reason, field):
    rejected.append(({name: row.get(name) for name in TRACE} |
                     {"bronze_snapshot_version": snapshot_version, "regra": reason, "campo": field}))
    counts["rejeitadas"] += 1


def reconcile(groups, existing, snapshot_version, run_id, rejected, counts):
    changes = []
    totals = defaultdict(lambda: {"itens": 0, "quantidade": 0, "bruto": Decimal(0), "desconto": Decimal(0)})
    for key, rows in groups.items():
        prior = existing.get(key)
        newest = max(row[UPDATE_FIELD] for row in rows)
        candidates = [row for row in rows if row[UPDATE_FIELD] == newest]
        counts["antigas"] += len(rows) - len(candidates)

        if prior is not None and prior[UPDATE_FIELD] > newest:
            counts["antigas"] += len(candidates)
            continue
        if len({payload(row) for row in candidates}) != 1 or (
            prior is not None and prior[UPDATE_FIELD] == newest
            and payload(prior) != payload(candidates[0])
        ):
            for row in candidates:
                reject(rejected, counts, row, snapshot_version, "conflito_mesma_atualizacao", UPDATE_FIELD)
            continue
        if prior is not None and prior[UPDATE_FIELD] == newest:
            counts["duplicadas"] += len(candidates)
            continue

        winner = min(candidates, key=lambda row: (row["_ingestion_id"], row["_source_row_number"]))
        if winner["status"] in STATUS_EXCLUIDOS:
            counts["filtradas"] += len(candidates)
            continue
        counts["duplicadas"] += len(candidates) - 1
        counts["inseridas" if prior is None else "atualizadas"] += 1
        winner.update(mes_referencia=winner["data_comercial"].strftime("%Y-%m"),
                      _bronze_snapshot_version=snapshot_version,
                      _silver_rule_version=RULE_VERSION, _silver_run_id=run_id)
        changes.append(winner)
        group = totals[(winner["data_comercial"], winner["codigo_canal"], winner["status"])]
        group["itens"] += 1
        group["quantidade"] += winner["quantidade"]
        group["bruto"] += winner["valor_bruto"]
        group["desconto"] += winner["valor_desconto"]

    assert counts["lidas"] == sum(value for name, value in counts.items() if name != "lidas")
    summaries = [{"data_comercial": day, "canal": channel, "status": status, **values}
                 for (day, channel, status), values in sorted(totals.items())]
    return changes, rejected, dict(counts), summaries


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


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Execution:
    def __init__(self, mode):
        self.start = utc_now()
        self.clock = perf_counter()
        self.run_id = uuid4().hex
        self.mode = mode
        self.report = {}
        self.status = "SUCCESS"
        print("=" * TABLE_WIDTH)
        print("SILVER TRANSFORMATION")
        print(SCRIPT_VERSION)
        print(f"RUN ID: {self.run_id}")
        print("=" * TABLE_WIDTH)
        print(table_border())
        print(table_row([header for header, _ in TABLE_COLUMNS]))
        print(table_border())

    @contextmanager
    def stage(self, name, description):
        start, clock = utc_now(), perf_counter()
        status = "SUCCESS"
        try:
            yield
        except Exception:
            status = "FAILURE"
            self.status = status
            raise
        finally:
            elapsed = perf_counter() - clock
            print(table_row([name, start, utc_now(), f"{elapsed:.3f}", duration_hhmmss(elapsed),
                             description, status]), flush=True)

    def summary(self):
        elapsed = perf_counter() - self.clock
        print(table_border())
        print()
        print("=" * 78)
        print("EXECUTION SUMMARY")
        print("=" * 78)
        print(f"STATUS                 : {self.status}")
        print(f"START UTC              : {self.start}")
        print(f"END UTC                : {utc_now()}")
        print(f"DURATION SEC           : {elapsed:.3f}")
        print(f"DURATION HH:MM:SS      : {duration_hhmmss(elapsed)}")
        print(f"MODE                   : {self.mode}")
        for name in ("bronze_versao_inicial", "bronze_versao_final", "silver_version"):
            value = self.report.get(name)
            print(f"{name.upper():<23}: {value if value is not None else '-'}")
        print(f"{'INGESTOES':<23}: {len(self.report.get('ingestoes', []))}")
        for name in ("lidas", "inseridas", "atualizadas", "duplicadas", "antigas", "filtradas", "rejeitadas"):
            print(f"{name.upper():<23}: {self.report.get('contagens', {}).get(name, 0)}")
        if log := self.report.get("arquivo_auditoria"):
            print(f"AUDITORIA              : {log}")


def finish_run(state_path, log_path, pending, checkpoint, silver_version, execution):
    report = pending["report"] | {"status": "concluido", "silver_version": silver_version}
    atomic_json(log_path, report)
    atomic_json(state_path, {"checkpoint": pending["next_checkpoint"] if pending["advance"] else checkpoint})
    execution.report = report | {"arquivo_auditoria": str(log_path)}


def delta_at(path):
    return DeltaTable(str(path)) if (path / "_delta_log").is_dir() else None


def run(args, bronze, output, execution):
    target = output / "delta_table"
    logs = output / "logs"
    state_path = logs / "controle.json"
    with execution.stage("DISCOVER", "Consultar versões Delta e identificar ingestões pendentes"):
        state = read_json(state_path, {})
        checkpoint = state.get("checkpoint")
        pending = state.get("pending")
        current_source = DeltaTable(str(bronze))
        current_target = delta_at(target)
        request = {"mode": args.modo, "ids": sorted(set(args.ingestion_id)), "rules": RULE_VERSION}
        if (current_target is not None and args.modo != "reconstruir"
                and current_target.metadata().partition_columns != ["mes_referencia"]):
            raise ValueError("Silver sem particionamento mensal. Execute com --modo reconstruir.")

        if pending:
            if pending["request"] != request:
                raise ValueError("Há uma execução pendente. Repita o mesmo modo e IDs para recuperá-la.")
            run_id = pending["report"]["silver_run_id"]
            if current_target is not None:
                for commit in current_target.history():
                    if commit.get("silver_run_id") == run_id:
                        pending["next_checkpoint"]["silver_id"] = current_target.metadata().id
                        finish_run(state_path, logs / f"{run_id}.json", pending, checkpoint, commit["version"], execution)
                        return
            if (current_target.version() if current_target is not None else None) != pending["target_before"]:
                raise ValueError("A Silver mudou durante uma execução pendente.")
            version = pending["report"]["bronze_versao_final"]
        else:
            run_id = execution.run_id
            version = current_source.version()

        snapshot = DeltaTable(str(bronze), version=version)
        source_id = snapshot.metadata().id
        if pending and pending["report"]["bronze_id"] != source_id:
            raise ValueError("A Bronze foi recriada durante uma execução pendente.")
        if args.modo != "reconstruir" and checkpoint:
            if (checkpoint["bronze_id"] != source_id or checkpoint["version"] > version
                    or checkpoint["rules"] != RULE_VERSION
                    or current_target is None or checkpoint["silver_id"] != current_target.metadata().id):
                raise ValueError("Bronze, Silver ou regras mudaram. Revise e use reconstruir.")

        first = checkpoint["version"] + 1 if checkpoint else 0
        if args.modo == "incremental" and not checkpoint and current_target is not None:
            raise ValueError("Silver sem checkpoint. Use reconstruir para alinhar os snapshots.")
        expected = new_ingestions(bronze, first, version) if args.modo != "reconstruir" and (
            checkpoint or args.modo == "incremental"
        ) else None
        ids = request["ids"] if args.modo == "lotes" else list(expected) if expected is not None else None

    if args.modo == "incremental" and ids == [] and checkpoint and not pending:
        with execution.stage("NO_NEW_DATA", "Nenhuma nova ingestão Bronze disponível"):
            execution.report = {"bronze_versao_final": version, "silver_version": current_target.version()}
        return

    with execution.stage("READ", "Ler os lotes selecionados e as chaves existentes"):
        actual_columns = {field.name for field in snapshot.schema().fields}
        required = {COLUMN_MAP[name] for name in FIELDS if name not in OPTIONAL} | set(TRACE)
        if missing := required - actual_columns:
            raise ValueError("Colunas Bronze ausentes: " + ", ".join(sorted(missing)))
        columns = sorted((set(COLUMN_MAP.values()) | set(TRACE)) & actual_columns)
        raw_rows = [] if ids == [] else snapshot.to_pyarrow_table(
            columns=columns,
            filters=[("_ingestion_id", "in", ids)] if ids is not None else None,
            engine="datafusion",
        ).to_pylist()
        observed = Counter(row["_ingestion_id"] for row in raw_rows)
        if args.modo == "incremental" and observed != expected:
            raise ValueError("A contagem das ingestões diverge do histórico Bronze.")
        if args.modo == "lotes" and set(ids) != set(observed):
            raise ValueError("Ingestão solicitada ausente no snapshot ativo.")

        existing = {}
        if current_target is not None and args.modo != "reconstruir" and raw_rows:
            comparison_columns = list(FIELDS)
            incoming_keys = {
                tuple(str(raw.get(COLUMN_MAP[field]) or "").strip() for field in BUSINESS_KEY)
                for raw in raw_rows
            }
            for row in current_target.to_pyarrow_table(columns=comparison_columns, engine="datafusion").to_pylist():
                key = business_key(row)
                if key in incoming_keys:
                    existing[key] = row

    with execution.stage("TRANSFORM", "Limpar, tipar e validar registros"):
        groups, rejects, counts = transform(raw_rows, version)
    with execution.stage("DEDUPLICATE", "Deduplicar, aplicar filtros e reconciliar atualizações"):
        changes, rejects, counts, summaries = reconcile(groups, existing, version, run_id, rejects, counts)
    report = {
        "silver_run_id": run_id, "status": "pendente", "modo": args.modo,
        "bronze_id": source_id, "bronze_versao_inicial": first if args.modo == "incremental" else None,
        "bronze_versao_final": version, "ingestoes": sorted(observed),
        "versao_regras": RULE_VERSION, "contagens": counts, "totais_publicados_no_lote": summaries,
        "rejeicoes": str(logs.parent / "rejeicoes" / f"{run_id}.json"),
    }
    advance = args.modo != "lotes"
    # A identidade de uma tabela nova é recuperada no commit, antes da conclusão.
    pending = {
        "request": request, "report": report, "advance": advance,
        "next_checkpoint": {"bronze_id": source_id, "version": version, "rules": RULE_VERSION},
        "target_before": current_target.version() if current_target is not None else None,
    }
    with execution.stage("PREPARE", "Salvar rejeições e estado recuperável da execução"):
        atomic_json(Path(report["rejeicoes"]), rejects)
        atomic_json(state_path, {"checkpoint": checkpoint, "pending": pending})

    with execution.stage("WRITE_DELTA", "Publicar tabela Delta particionada por mês de referência"):
        arrow = pa.Table.from_pylist(changes, schema=SCHEMA)
        commit = CommitProperties(custom_metadata={"silver_run_id": run_id}, max_commit_retries=0)
        if current_target is None or args.modo == "reconstruir":
            write_deltalake(str(target), arrow, mode="error" if current_target is None else "overwrite",
                           partition_by=["mes_referencia"],
                           schema_mode="overwrite" if current_target is not None else None,
                           commit_properties=commit)
        elif changes:
            predicate = " AND ".join(f't."{name}" = s."{name}"' for name in BUSINESS_KEY)
            (current_target.merge(arrow, predicate, source_alias="s", target_alias="t", commit_properties=commit)
             .when_matched_update_all(predicate=f's."{UPDATE_FIELD}" > t."{UPDATE_FIELD}"')
             .when_not_matched_insert_all().execute())
        updated = DeltaTable(str(target))
        pending["next_checkpoint"]["silver_id"] = updated.metadata().id

    with execution.stage("AUDIT", "Concluir auditoria e atualizar checkpoint quando aplicável"):
        finish_run(state_path, logs / f"{run_id}.json", pending, checkpoint, updated.version(), execution)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=("incremental", "lotes", "reconstruir"), default=MODO_EXECUCAO)
    parser.add_argument("--ingestion-id", action="append", default=[])
    args = parser.parse_args()
    if bool(args.ingestion_id) != (args.modo == "lotes"):
        parser.error("Informe --ingestion-id uma ou mais vezes somente com --modo lotes.")
    execution = Execution(args.modo)
    try:
        with execution.stage("CONFIG", "Validar configuração, caminhos e contrato da fonte"):
            validate_config()
            bronze = (CASE_ROOT / BRONZE_PATH).resolve()
            output = (CASE_ROOT / SILVER_PATH).resolve()
            if output == bronze or output in bronze.parents or bronze in output.parents:
                raise ValueError("Os caminhos Bronze e Silver devem ser independentes.")
            for name in ("logs", "rejeicoes"):
                (output / name).mkdir(parents=True, exist_ok=True)
        with lock(output / "logs" / "silver.lock"):
            run(args, bronze, output, execution)
    except Exception:
        execution.status = "FAILURE"
        raise
    finally:
        execution.summary()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FALHOU: {error}", file=sys.stderr)
        sys.exit(1)
