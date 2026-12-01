"""Tests du contrôle d'accès : un utilisateur ne voit jamais un document d'un autre groupe."""
import numpy as np
import pytest
from qdrant_client import QdrantClient, models

from src.acces.controle import lire_fichier_image, verifier_acces_document
from src.acces.utilisateurs import (AccesRefuse, Utilisateur, charger_utilisateurs,
                                    filtre_acces, obtenir_utilisateur)
from src.ingestion.inventaire import lire_inventaire

DIM = 8
COLLECTION = "test"


@pytest.fixture(scope="module")
def utilisateurs():
    return charger_utilisateurs("config/utilisateurs.yaml")


@pytest.fixture(scope="module")
def index():
    documents = {d.document_id: d for d in lire_inventaire("corpus")}
    client = QdrantClient(":memory:")
    client.create_collection(COLLECTION, vectors_config=models.VectorParams(
        size=DIM, distance=models.Distance.COSINE))
    rng = np.random.default_rng(0)
    vecteurs, points = {}, []
    for i, (doc_id, d) in enumerate(documents.items()):
        v = rng.normal(size=DIM)
        v /= np.linalg.norm(v)
        vecteurs[doc_id] = v
        points.append(models.PointStruct(id=i, vector=v.tolist(), payload={
            "document_id": doc_id, "groupes_acces": list(d.groupes_acces)}))
    client.upsert(COLLECTION, points)
    return client, documents, vecteurs


def chercher(client, vecteur, utilisateur=None):
    return client.query_points(
        collection_name=COLLECTION, query=vecteur.tolist(), limit=100, with_payload=True,
        query_filter=filtre_acces(utilisateur) if utilisateur else None).points


def test_technicien_pompes_ne_voit_jamais_un_document_groupes(index, utilisateurs):
    client, documents, vecteurs = index
    cible = "manuel_ge_c"                          # la question cible directement ce document
    assert "techniciens_pompes" not in documents[cible].groupes_acces
    assert chercher(client, vecteurs[cible])[0].payload["document_id"] == cible  # sans filtre : il sort en tête
    resultats = chercher(client, vecteurs[cible], utilisateurs["tech_pompes_01"])
    assert resultats
    assert all("techniciens_pompes" in r.payload["groupes_acces"] for r in resultats)
    assert cible not in {r.payload["document_id"] for r in resultats}


def test_technicien_groupes_ne_voit_jamais_un_document_pompes(index, utilisateurs):
    client, documents, vecteurs = index
    cible = "manuel_pompe_a"
    assert "techniciens_groupes" not in documents[cible].groupes_acces
    assert chercher(client, vecteurs[cible])[0].payload["document_id"] == cible
    resultats = chercher(client, vecteurs[cible], utilisateurs["tech_groupes_01"])
    assert resultats
    assert all("techniciens_groupes" in r.payload["groupes_acces"] for r in resultats)
    assert cible not in {r.payload["document_id"] for r in resultats}


def test_responsable_voit_les_deux_familles(index, utilisateurs):
    client, documents, vecteurs = index
    ids = {r.payload["document_id"] for r in chercher(client, vecteurs["manuel_ge_c"], utilisateurs["resp_01"])}
    assert {"manuel_ge_c", "manuel_pompe_a"} <= ids


def test_utilisateur_inconnu_ou_sans_groupe_est_refuse(utilisateurs):
    with pytest.raises(AccesRefuse):
        obtenir_utilisateur("inconnu", utilisateurs)
    with pytest.raises(AccesRefuse):
        obtenir_utilisateur("sans_groupe", {"sans_groupe": Utilisateur("sans_groupe", ())})
    with pytest.raises(AccesRefuse):
        filtre_acces(Utilisateur("sans_groupe", ()))


def test_ouverture_image_refusee_hors_groupe(index, utilisateurs, tmp_path):
    _, documents, _ = index
    fichier = tmp_path / "extraits" / "manuel_ge_c" / "page_005_image_7.png"
    fichier.parent.mkdir(parents=True)
    fichier.write_bytes(b"png")
    dossier = tmp_path / "extraits"
    with pytest.raises(AccesRefuse):
        lire_fichier_image(utilisateurs["tech_pompes_01"], "manuel_ge_c", fichier, documents, dossier)
    with pytest.raises(AccesRefuse):
        verifier_acces_document(utilisateurs["tech_pompes_01"], "document_inexistant", documents)
    assert lire_fichier_image(utilisateurs["resp_01"], "manuel_ge_c", fichier, documents, dossier) == b"png"


