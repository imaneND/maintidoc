"""Stockage des métadonnées dans PostgreSQL : table des documents et table des passages."""
from __future__ import annotations
from dataclasses import dataclass

import json
import os
from pathlib import Path

import psycopg

from src.ingestion.inventaire import Document

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id    TEXT PRIMARY KEY,
    titre          TEXT NOT NULL,
    famille        TEXT NOT NULL,
    equipement_ids TEXT[] NOT NULL,
    type_document  TEXT NOT NULL,
    version        TEXT NOT NULL,
    nb_pages       INTEGER NOT NULL,
    langue         TEXT NOT NULL,
    format         TEXT NOT NULL,
    groupes_acces  TEXT[] NOT NULL,
    usage_test     TEXT,
    fichier        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS passages (
    passage_id    TEXT PRIMARY KEY,
    element_id    TEXT NOT NULL,
    document_id   TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    page          INTEGER NOT NULL,
    type_element  TEXT NOT NULL,
    contenu       TEXT NOT NULL,
    fichier_image TEXT
);
CREATE INDEX IF NOT EXISTS idx_passages_document_page ON passages (document_id, page);
"""


def charger_env(chemin=".env") -> None:
    """Lit un fichier .env minimal (CLE=valeur) sans écraser les variables déjà définies."""
    p = Path(chemin)
    if not p.is_file():
        return
    for ligne in p.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            cle, valeur = ligne.split("=", 1)
            os.environ.setdefault(cle.strip(), valeur.strip())


def connexion() -> psycopg.Connection:
    charger_env()
    if not os.environ.get("POSTGRES_PASSWORD"):
        raise RuntimeError("POSTGRES_PASSWORD n'est pas défini (fichier .env ou variable d'environnement).")
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "maintidoc"),
        user=os.environ.get("POSTGRES_USER", "maintidoc"),
        password=os.environ["POSTGRES_PASSWORD"])


def creer_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(SCHEMA)


def charger_documents(conn, documents: list[Document]) -> None:
    with conn.cursor() as cur:
        for d in documents:
            cur.execute(
                """INSERT INTO documents (document_id, titre, famille, equipement_ids, type_document,
                       version, nb_pages, langue, format, groupes_acces, usage_test, fichier)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (document_id) DO UPDATE SET
                       titre=EXCLUDED.titre, famille=EXCLUDED.famille,
                       equipement_ids=EXCLUDED.equipement_ids, type_document=EXCLUDED.type_document,
                       version=EXCLUDED.version, nb_pages=EXCLUDED.nb_pages, langue=EXCLUDED.langue,
                       format=EXCLUDED.format, groupes_acces=EXCLUDED.groupes_acces,
                       usage_test=EXCLUDED.usage_test, fichier=EXCLUDED.fichier""",
                (d.document_id, d.titre, d.famille, list(d.equipement_ids), d.type_document,
                 d.version, d.nb_pages, d.langue, d.format, list(d.groupes_acces),
                 d.usage_test, d.chemin.as_posix()))


def charger_passages(conn, chemin_jsonl) -> int:
    """Remplace tout le contenu de la table passages par celui de passages.jsonl."""
    lignes = []
    with open(chemin_jsonl, encoding="utf-8") as f:
        for ligne in f:
            p = json.loads(ligne)
            lignes.append((p["passage_id"], p["element_id"], p["document_id"], p["page"],
                           p["type_element"], p["contenu"], p["fichier_image"]))
    with conn.cursor() as cur:
        cur.execute("DELETE FROM passages")
        cur.executemany(
            """INSERT INTO passages (passage_id, element_id, document_id, page, type_element,
                   contenu, fichier_image) VALUES (%s,%s,%s,%s,%s,%s,%s)""", lignes)
    return len(lignes)

@dataclass(frozen=True)
class DocumentDroits:
    """Droits d'accès d'un document, lus dans PostgreSQL."""
    document_id: str
    groupes_acces: tuple[str, ...]
    chemin: Path


class DocumentsPostgres:
    """Même interface que le dictionnaire {document_id: Document} utilisé par src/acces/controle.py :
    seule la méthode get est nécessaire. Sans connexion fournie, une connexion est ouverte à chaque appel."""

    def __init__(self, conn=None):
        self._conn = conn

    def get(self, document_id, defaut=None):
        requete = "SELECT groupes_acces, fichier FROM documents WHERE document_id = %s"
        if self._conn is not None:
            ligne = self._conn.execute(requete, (document_id,)).fetchone()
        else:
            with connexion() as conn:
                ligne = conn.execute(requete, (document_id,)).fetchone()
        if ligne is None:
            return defaut
        return DocumentDroits(document_id, tuple(ligne[0]), Path(ligne[1]))
    

class PassagesPostgres:
    """Lecture des passages d'une page dans PostgreSQL (après contrôle d'accès, voir src/acces/controle.py)."""

    def __init__(self, conn=None):
        self._conn = conn

    def texte_page(self, document_id: str, page: int) -> list[dict]:
        requete = ("SELECT passage_id, type_element, contenu, fichier_image FROM passages "
                   "WHERE document_id = %s AND page = %s ORDER BY passage_id")
        if self._conn is not None:
            lignes = self._conn.execute(requete, (document_id, page)).fetchall()
        else:
            with connexion() as conn:
                lignes = conn.execute(requete, (document_id, page)).fetchall()
        return [{"passage_id": l[0], "type_element": l[1], "contenu": l[2], "fichier_image": l[3]}
                for l in lignes]