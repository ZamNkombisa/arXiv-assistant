import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from .config import settings


def connect() -> psycopg.Connection:
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    register_vector(conn)
    return conn


if __name__ == "__main__":
    with connect() as conn:
        row = conn.execute("SELECT count(*) AS n FROM papers").fetchone()
        print(f"papers in database: {row['n']}")