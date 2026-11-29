"""Indexation du corpus dans Qdrant : texte (BGE-M3) et images (OpenCLIP xlm-roberta).

Usage : python scripts/indexer.py [--passages data/passages.jsonl] [--qdrant data/qdrant] [document_id ...]
Chaque exécution recrée les collections : pour un essai partiel, utiliser un autre --qdrant.
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.indexation.encodeurs import EncodeurTexte, creer_encodeur_image
from src.indexation.qdrant_store import (COLLECTION_IMAGES, COLLECTION_TEXTE, creer_client,
                                         indexer, preparer_collection)

TYPES_VISUELS = {"figure", "image", "page_ocr"}   # éléments qui ont une image


def lire_passages(chemin, documents) -> list[dict]:
    passages = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            p = json.loads(ligne)
            if not documents or p["document_id"] in documents:
                passages.append(p)
    return passages


def encoder_par_blocs(fonction, elements, taille, etiquette) -> np.ndarray:
    sorties, debut = [], time.perf_counter()
    for i in range(0, len(elements), taille):
        sorties.append(fonction(elements[i:i + taille]))
        fait = min(i + taille, len(elements))
        print(f"  {etiquette} : {fait}/{len(elements)} ({time.perf_counter() - debut:.0f} s)", flush=True)
    return np.vstack(sorties)


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexation Qdrant du corpus MaintiDoc")
    parser.add_argument("--passages", default="data/passages.jsonl")
    parser.add_argument("--qdrant", default="data/qdrant", help="dossier du mode local")
    parser.add_argument("documents", nargs="*", help="document_id à indexer (par défaut : tous)")
    args = parser.parse_args()

    passages = lire_passages(args.passages, set(args.documents))
    textes = [p for p in passages if p["contenu"].strip()]
    visuels = [p for p in passages if p["type_element"] in TYPES_VISUELS
               and p["fichier_image"] and Path(p["fichier_image"]).is_file()]
    print(f"{len(textes)} passages texte, {len(visuels)} images à indexer")

    client = creer_client(args.qdrant)
    try:
        debut = time.perf_counter()
        encodeur = EncodeurTexte()
        vecteurs = encoder_par_blocs(encodeur.encoder, [p["contenu"] for p in textes], 64, "texte")
        preparer_collection(client, COLLECTION_TEXTE, encodeur.dimension)
        indexer(client, COLLECTION_TEXTE, textes, vecteurs)
        t_texte = time.perf_counter() - debut
        del encodeur
        gc.collect()

        debut = time.perf_counter()
        encodeur = creer_encodeur_image("openclip")
        vecteurs = encoder_par_blocs(encodeur.encoder_images, [p["fichier_image"] for p in visuels],
                                     32, "images")
        preparer_collection(client, COLLECTION_IMAGES, encodeur.dimension)
        indexer(client, COLLECTION_IMAGES, visuels, vecteurs)
        t_images = time.perf_counter() - debut

        for nom in (COLLECTION_TEXTE, COLLECTION_IMAGES):
            print(f"{nom} : {client.count(collection_name=nom, exact=True).count} points")
        print(f"Temps d'indexation : texte {t_texte:.0f} s, images {t_images:.0f} s, "
              f"total {t_texte + t_images:.0f} s")
    finally:
        client.close()


if __name__ == "__main__":
    main()