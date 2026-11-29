"""Ingestion complète du corpus : extraction, découpage, métadonnées.

Usage : python scripts/ingest.py --corpus corpus/ [--sortie data] [document_id ...]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.extraction import extraire_document
from src.ingestion.inventaire import lire_inventaire
from src.ingestion.passages import vers_passages


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestion du corpus MaintiDoc")
    parser.add_argument("--corpus", default="corpus", help="dossier du corpus (avec inventaire.csv)")
    parser.add_argument("--sortie", default="data", help="dossier de sortie (extraits + passages.jsonl)")
    parser.add_argument("documents", nargs="*", help="document_id à traiter (par défaut : tous)")
    args = parser.parse_args()

    sortie = Path(args.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    documents = [d for d in lire_inventaire(args.corpus)
                 if not args.documents or d.document_id in args.documents]
    if not documents:
        sys.exit("Aucun document à traiter.")

    debut = time.perf_counter()
    total = Counter()
    chemin_jsonl = sortie / "passages.jsonl"
    with open(chemin_jsonl, "w", encoding="utf-8") as f:
        for d in documents:
            passages = vers_passages(extraire_document(d, sortie / "extraits"))
            for p in passages:
                f.write(json.dumps({
                    "passage_id": p.passage_id,
                    "element_id": p.element_id,
                    "document_id": d.document_id,
                    "titre": d.titre,
                    "version": d.version,
                    "page": p.page,
                    "type_element": p.type,
                    "famille": d.famille,
                    "equipement_ids": list(d.equipement_ids),
                    "groupes_acces": list(d.groupes_acces),
                    "langue": d.langue,
                    "usage_test": d.usage_test,
                    "contenu": p.contenu,
                    "fichier_image": p.fichier_image.as_posix() if p.fichier_image else None,
                }, ensure_ascii=False) + "\n")
            total.update(p.type for p in passages)
            print(f"{d.document_id:28} {len(passages):4} passages")

    print(f"\n{sum(total.values())} passages : {dict(total)}")
    print(f"Écrit : {chemin_jsonl}  ({time.perf_counter() - debut:.0f} s)")


if __name__ == "__main__":
    main()