"""Charge l'inventaire et les passages dans PostgreSQL.

Usage : python scripts/charger_postgres.py [--corpus corpus] [--passages data/passages.jsonl]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.inventaire import lire_inventaire
from src.stockage.postgres import charger_documents, charger_passages, connexion, creer_schema


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", default="corpus")
    parser.add_argument("--passages", default="data/passages.jsonl")
    args = parser.parse_args()

    documents = lire_inventaire(args.corpus)
    with connexion() as conn:
        creer_schema(conn)
        charger_documents(conn, documents)
        n = charger_passages(conn, args.passages)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM documents")
            nb_documents = cur.fetchone()[0]
            cur.execute("SELECT g, count(*) FROM documents, unnest(groupes_acces) AS g GROUP BY g ORDER BY g")
            par_groupe = cur.fetchall()
    print(f"{nb_documents} documents, {n} passages chargés")
    print("Documents par groupe d'accès :", dict(par_groupe))


if __name__ == "__main__":
    main()