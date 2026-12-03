"""GOLD LOAD | v0103 | Publicação de itens da Silver no PostgreSQL."""
from argparse import ArgumentParser
from contextlib import contextmanager
from datetime import date, datetime, timezone
import os
from pathlib import Path
import sys
import textwrap
from time import perf_counter
from uuid import uuid4

import psycopg
from deltalake import DeltaTable
from dotenv import load_dotenv

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================
ROOT = Path(__file__).resolve().parent.parent
SILVER_PATH = ROOT / "04_lakehouse/02_silver/vendas/delta_table"
ENV_PATH = ROOT / ".env"
DSN_ENV = "GOLD_DATABASE_URL"
SCRIPT_VERSION = "v0103"
MODO_EXECUCAO = "incremental"  # incremental ou reconstruir
KEY = ("sistema_origem", "escopo_origem", "codigo_venda", "id_item_origem")
SOURCE_CODES = ("sku", "codigo_canal", "codigo_cliente", "matricula")
DIM_IDS = ("produto_id", "canal_id", "cliente_id", "funcionario_id")
VALUES = (
    "vendido_em", "data_comercial", "quantidade", "preco_unitario",
    "valor_bruto", "valor_desconto", "status", "atualizado_em_origem",
)
SOURCE = KEY + SOURCE_CODES + VALUES
TARGET = KEY + DIM_IDS + VALUES

CREATE_STAGE = """
create temporary table stage_vendas on commit drop as
select sistema_origem, escopo_origem, codigo_venda, id_item_origem,
       null::text as sku, null::text as codigo_canal,
       null::text as codigo_cliente, null::text as matricula,
       vendido_em, data_comercial, quantidade, preco_unitario,
       valor_bruto, valor_desconto, status, atualizado_em_origem
from gold.fato_vendas with no data
"""

RESOLVE_DIMENSIONS = """
create temporary table resolved_vendas on commit drop as
select s.*, p.produto_id, c.canal_id, cl.cliente_id, f.funcionario_id
from stage_vendas s
left join gold.dim_produto p on p.sku = s.sku
left join gold.dim_canal c on c.codigo = s.codigo_canal
left join gold.dim_clientes cl on cl.codigo_cliente = s.codigo_cliente
left join gold.dim_funcionarios f on f.matricula = s.matricula
"""

DIMENSION_AUDIT = """
select count(*),
       count(*) filter (where produto_id is null),
       count(*) filter (where canal_id is null),
       count(*) filter (where codigo_cliente is not null and cliente_id is null),
       count(*) filter (where matricula is not null and funcionario_id is null)
from resolved_vendas
"""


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
    for (_, width), value in zip(TABLE_COLUMNS, values):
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
        print("GOLD LOAD")
        print(SCRIPT_VERSION)
        print(f"RUN ID: {self.run_id}")
        print(f"MODE: {mode}")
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
        print("\n" + "=" * 78)
        print("EXECUTION SUMMARY")
        print("=" * 78)
        fields = {
            "STATUS": self.status,
            "START UTC": self.start,
            "END UTC": utc_now(),
            "DURATION SEC": f"{elapsed:.3f}",
            "DURATION HH:MM:SS": duration_hhmmss(elapsed),
            "MODE": self.mode,
            **self.report,
        }
        for label, value in fields.items():
            print(f"{label:<31}: {value}")


def upsert(cursor, mode):
    """Publica itens novos e atualiza somente linhas elegíveis."""
    columns = ", ".join(TARGET)
    fields = DIM_IDS + VALUES
    updates = ", ".join(f"{name} = excluded.{name}" for name in fields)
    predicate = "excluded.atualizado_em_origem > fato.atualizado_em_origem"
    if mode == "reconstruir":
        source_values = ", ".join(f"excluded.{name}" for name in fields)
        target_values = ", ".join(f"fato.{name}" for name in fields)
        predicate = f"""
            excluded.atualizado_em_origem >= fato.atualizado_em_origem
            and row({source_values}) is distinct from row({target_values})
        """
    cursor.execute(f"""
        insert into gold.fato_vendas as fato ({columns})
        select {columns} from resolved_vendas where true
        order by {", ".join(KEY)}
        on conflict ({", ".join(KEY)}) do update set {updates}
        where {predicate}
    """)
    return cursor.rowcount


def stage_snapshot(cursor, dataset):
    cursor.execute(CREATE_STAGE)
    cursor.execute(f"alter table stage_vendas add primary key ({', '.join(KEY)})")
    rows = 0
    with cursor.copy(f"copy stage_vendas ({', '.join(SOURCE)}) from stdin") as copy:
        for batch in dataset.to_batches(columns=list(SOURCE), batch_size=10_000):
            for row in batch.to_pylist():
                copy.write_row(tuple(row[name] for name in SOURCE))
            rows += batch.num_rows
    return rows


def load(connection, dataset, args, execution):
    report = execution.report
    with connection.cursor() as cursor:
        with execution.stage("STAGING", "Copiar itens da Silver e validar a chave de origem"):
            rows = stage_snapshot(cursor, dataset)
            report["LINHAS SILVER"] = rows

        if not rows:
            with execution.stage("NO_ROWS", "Nenhum item encontrado no recorte selecionado"):
                report["LINHAS PUBLICADAS"] = 0
            return 0

        with execution.stage("VALIDATE", "Resolver e validar referências das dimensões Gold"):
            cursor.execute(RESOLVE_DIMENSIONS)
            cursor.execute(DIMENSION_AUDIT)
            _, products, channels, clients, employees = cursor.fetchone()
            report.update({
                "LINHAS SEM PRODUTO": products,
                "LINHAS SEM CANAL": channels,
                "CLIENTE SEM CORRESPONDÊNCIA": clients,
                "FUNCIONÁRIO SEM CORRESPONDÊNCIA": employees,
            })
            if products or channels or clients or employees:
                raise ValueError("Cadastre nas dimensões as referências da Silver que estão ausentes.")

        if args.aplicar:
            with execution.stage("UPSERT", "Publicar os itens elegíveis em lote"):
                return upsert(cursor, args.modo)
        with execution.stage("DRY_RUN", "Validação concluída sem publicar na fato"):
            report["LINHAS PUBLICADAS"] = 0
        return 0


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=("incremental", "reconstruir"), default=MODO_EXECUCAO)
    parser.add_argument("--mes", help="Partição AAAA-MM, opcional no modo incremental.")
    parser.add_argument("--aplicar", action="store_true", help="Confirma a carga na Gold.")
    args = parser.parse_args()
    execution = Execution(args.modo)
    execution.report.update({
        "OPERAÇÃO": "PUBLICAR" if args.aplicar else "VALIDAR",
        "RECORTE": args.mes or "BASE COMPLETA",
    })
    try:
        with execution.stage("CONFIG", "Validar modo, recorte e configuração da conexão"):
            if args.modo not in ("incremental", "reconstruir"):
                raise ValueError("MODO_EXECUCAO deve ser incremental ou reconstruir.")
            if args.modo == "reconstruir" and args.mes:
                raise ValueError("O modo reconstruir lê toda a Silver. Remova --mes.")
            if args.mes:
                month = date.fromisoformat(f"{args.mes}-01")
                if month.isoformat()[:7] != args.mes:
                    raise ValueError("--mes deve estar no formato AAAA-MM.")
            load_dotenv(ENV_PATH, override=False, interpolate=False, encoding="utf-8-sig")
            dsn = os.environ.get(DSN_ENV, "").strip()
            if not dsn:
                raise ValueError(f"Defina {DSN_ENV} no ambiente ou no arquivo {ENV_PATH}.")

        with execution.stage("READ_SILVER", "Abrir a versão Delta e selecionar as partições"):
            silver = DeltaTable(str(SILVER_PATH))
            execution.report["VERSÃO SILVER"] = silver.version()
            if args.mes:
                if "mes_referencia" not in silver.metadata().partition_columns:
                    raise ValueError("A Silver precisa estar particionada por mes_referencia para usar --mes.")
                dataset = silver.to_pyarrow_dataset(
                    file_pruning_predicate=[("mes_referencia", "=", args.mes)],
                )
            else:
                dataset = silver.to_pyarrow_dataset()

        with execution.stage("CONNECT", "Conectar ao PostgreSQL de destino"):
            connection = psycopg.connect(dsn, connect_timeout=10)

        with connection:
            published = load(connection, dataset, args, execution)
            if args.aplicar:
                with execution.stage("COMMIT", "Confirmar a transação da carga"):
                    connection.commit()
                execution.report["LINHAS PUBLICADAS"] = published
                execution.report["LINHAS SEM ALTERAÇÃO"] = execution.report["LINHAS SILVER"] - published
    except psycopg.Error as error:
        execution.status = "FAILURE"
        execution.report["SQLSTATE"] = error.sqlstate or "-"
        execution.report["ERRO"] = (
            "Chave de item duplicada no lote."
            if error.sqlstate == "23505"
            else "Falha no PostgreSQL. Confira conexão, permissões e schema."
        )
    except Exception as error:
        execution.status = "FAILURE"
        execution.report["ERRO"] = str(error)
    finally:
        execution.summary()
    return int(execution.status != "SUCCESS")


if __name__ == "__main__":
    sys.exit(main())
