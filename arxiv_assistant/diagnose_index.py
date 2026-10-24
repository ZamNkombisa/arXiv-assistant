from .db import connect


def one(conn, sql: str) -> int:
    return conn.execute(sql).fetchone()["n"]


def show(rows: list[dict], fields: list[str], width: int = 100) -> None:
    for r in rows:
        print("   " + " | ".join(str(r[f])[:width] for f in fields))


def main() -> None:
    with connect() as conn:
        total = one(conn, "SELECT count(*) AS n FROM chunks")
        papers = one(conn, "SELECT count(DISTINCT arxiv_id) AS n FROM chunks")
        sections = one(conn, "SELECT count(*) AS n FROM (SELECT DISTINCT arxiv_id, section FROM chunks) s")
        print(f"index: {papers} papers, {sections} distinct sections, {total} chunks\n")

        stamp = r"arxiv:\s?[0-9]{4}\.[0-9]{4,5}v[0-9]"
        n = one(conn, f"SELECT count(*) AS n FROM chunks WHERE text ~* '{stamp}'")
        print(f"1. chunks containing an arXiv margin stamp: {n}")
        n = one(conn, f"SELECT count(*) AS n FROM (SELECT DISTINCT arxiv_id, section FROM chunks "
                      f"WHERE section ~* '{stamp}' OR section ~ '\\[[a-z]+\\.[A-Z]+\\]') s")
        print(f"   section titles containing a stamp or category tag: {n}")
        show(conn.execute(f"SELECT DISTINCT section FROM chunks WHERE section ~* '{stamp}' "
                          f"OR section ~ '\\[[a-z]+\\.[A-Z]+\\]' LIMIT 6").fetchall(), ["section"])

        suspicious = ("length(section) > 60 OR section ~ '[0-9]{3,}' OR section ~ '[(,]' "
                      "OR array_length(string_to_array(section, ' '), 1) > 9")
        n = one(conn, f"SELECT count(*) AS n FROM (SELECT DISTINCT arxiv_id, section FROM chunks WHERE {suspicious}) s")
        print(f"\n2. section titles that look wrong (too long, digits, brackets, commas): {n} of {sections}")
        show(conn.execute(f"SELECT DISTINCT arxiv_id, section FROM chunks WHERE {suspicious} "
                          f"ORDER BY arxiv_id LIMIT 14").fetchall(), ["arxiv_id", "section"])

        n = one(conn, "SELECT count(*) AS n FROM (SELECT arxiv_id FROM chunks GROUP BY arxiv_id "
                      "HAVING count(DISTINCT section) <= 2) s")
        print(f"\n3. papers where fewer than 3 distinct sections were found: {n} of {papers}")

        years = ("(SELECT count(*) FROM regexp_matches(text, '\\m(19|20)[0-9]{2}\\M', 'g'))")
        n = one(conn, f"SELECT count(*) AS n FROM chunks WHERE section <> 'Abstract' AND {years} >= 8")
        print(f"\n4. chunks with 8 or more years in them (likely reference lists): {n}")
        show(conn.execute(f"SELECT arxiv_id, section, left(text, 70) AS start FROM chunks "
                          f"WHERE section <> 'Abstract' AND {years} >= 8 LIMIT 6").fetchall(),
             ["arxiv_id", "section", "start"], 70)

        digits = "length(regexp_replace(text, '[^0-9]', '', 'g'))::float / length(text)"
        n = one(conn, f"SELECT count(*) AS n FROM chunks WHERE {digits} > 0.2")
        print(f"\n5. chunks where over 20% of the characters are digits (tables): {n}")

        n = one(conn, "SELECT count(*) AS n FROM (SELECT DISTINCT unnest(regexp_split_to_array(text, '\\s+')) AS w "
                      "FROM chunks) t WHERE w ~ '^[A-Za-z]{22,}$'")
        print(f"\n6. distinct word-like tokens of 22+ letters (often glued words): {n}")
        show(conn.execute("SELECT w AS n FROM (SELECT DISTINCT unnest(regexp_split_to_array(text, '\\s+')) AS w "
                          "FROM chunks) t WHERE w ~ '^[A-Za-z]{22,}$' LIMIT 12").fetchall(), ["n"])


if __name__ == "__main__":
    main()