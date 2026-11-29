"""Stockage Qdrant : collections, identifiants de points, charge utile et indexation."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models

COLLECTION_TEXTE = "maintidoc_texte"
COLLECTION_IMAGES = "maintidoc_images"
CHEMIN_LOCAL = "data/qdrant"
TAILLE_LOT_UPSERT = 128
CHAMPS_PAYLOAD = ("passage_id", "element_id", "document_id", "titre", "version", "page",
                  "type_element", "famille", "equipement_ids", "groupes_acces", "langue",
                  "usage_test", "fichier_image", "contenu")


def creer_client(chemin_local=CHEMIN_LOCAL) -> QdrantClient:
    """Serveur Qdrant si QDRANT_URL est défini, sinon mode local (dossier sur disque)."""
    url = os.environ.get("QDRANT_URL")
    if url:
        return QdrantClient(url=url)
    Path(chemin_local).mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(chemin_local))


def point_id(passage_id: str) -> str:
    """Qdrant n'accepte que des entiers ou des UUID : on dérive un UUID stable du passage_id."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, passage_id))


def preparer_collection(client: QdrantClient, nom: str, dimension: int) -> None:
    """(Re)crée une collection vide, similarité cosinus."""
    if client.collection_exists(nom):
        client.delete_collection(nom)
    client.create_collection(
        collection_name=nom,
        vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE))
    if os.environ.get("QDRANT_URL"):     # les index de charge utile n'ont d'effet qu'en mode serveur
        for champ in ("groupes_acces", "document_id", "type_element"):
            client.create_payload_index(collection_name=nom, field_name=champ,
                                        field_schema=models.PayloadSchemaType.KEYWORD)


def indexer(client: QdrantClient, collection: str, passages: list[dict], vecteurs) -> None:
    """Insère les passages avec leurs vecteurs ; les métadonnées sont dans la charge utile."""
    for debut in range(0, len(passages), TAILLE_LOT_UPSERT):
        fin = debut + TAILLE_LOT_UPSERT
        points = [models.PointStruct(id=point_id(p["passage_id"]), vector=v.tolist(),
                                     payload={c: p.get(c) for c in CHAMPS_PAYLOAD})
                  for p, v in zip(passages[debut:fin], vecteurs[debut:fin])]
        client.upsert(collection_name=collection, points=points)