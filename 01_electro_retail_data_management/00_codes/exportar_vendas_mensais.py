"""Exporta o resumo mensal da Gold ou abre o servidor local do painel."""
import argparse
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR = ROOT / "02_database" / "querys"
SQL_PATH = QUERY_DIR / "vendas_mensais.sql"
CSV_PATH = QUERY_DIR / "vendas_mensais.csv"
FIELDS = ("mes", "quantidade_vendas", "valor_liquido")
ROUTES = {
    "/": (ROOT / "vendas_mensais.html", "text/html; charset=utf-8"),
    "/vendas_mensais.html": (ROOT / "vendas_mensais.html", "text/html; charset=utf-8"),
    "/02_database/querys/vendas_mensais.csv": (CSV_PATH, "text/csv; charset=utf-8"),
}


def exportar():
    load_dotenv(ROOT / ".env", override=False, interpolate=False, encoding="utf-8-sig")
    dsn = os.environ.get("GOLD_DATABASE_URL", "").strip()
    if not dsn:
        raise ValueError("Defina GOLD_DATABASE_URL no .env da raiz do projeto.")

    query = SQL_PATH.read_text(encoding="utf-8-sig")
    with psycopg.connect(dsn, connect_timeout=10) as connection:
        connection.read_only = True
        with connection.cursor() as cursor:
            cursor.execute(query)
            if cursor.description is None or tuple(col.name for col in cursor.description) != FIELDS:
                raise ValueError("O SQL deve retornar mes, quantidade_vendas e valor_liquido, nessa ordem.")
            rows = cursor.fetchall()

    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=QUERY_DIR, suffix=".tmp", delete=False,
    ) as temporary:
        path = Path(temporary.name)
    try:
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        path.replace(CSV_PATH)
    finally:
        path.unlink(missing_ok=True)

    print(f"{len(rows)} mês(es) exportado(s) para {CSV_PATH}")


class ServidorPainel(BaseHTTPRequestHandler):
    """Publica somente o HTML e o CSV agregado."""

    def do_GET(self):
        route = ROUTES.get(urlsplit(self.path).path)
        if route is None:
            self.send_error(404)
            return
        path, content_type = route
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            self.send_error(404, "Arquivo ainda nao gerado")
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servir", action="store_true", help="Abre o painel em localhost.")
    args = parser.parse_args()
    try:
        if args.servir:
            with ThreadingHTTPServer(("127.0.0.1", 8000), ServidorPainel) as server:
                print("Painel em http://127.0.0.1:8000", flush=True)
                server.serve_forever()
        else:
            exportar()
    except KeyboardInterrupt:
        return 0
    except psycopg.Error as error:
        print(f"Falha na consulta PostgreSQL (SQLSTATE: {error.sqlstate or '-'})", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
