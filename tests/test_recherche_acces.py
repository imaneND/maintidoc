"""Tests de la recherche : le filtre d'accès s'applique dans Moteur.rechercher, avant toute requête."""
import numpy as np
import pytest
from qdrant_client import QdrantClient, models

from src.acces.utilisateurs import AccesRefuse
from src.indexation.qdrant_store import COLLECTION_IMAGES, COLLECTION_TEXTE
from src.ingestion.inventaire import lire_inventaire
from src.recherche.recherche import Moteur


class FauxEncodeur:
    """Le vecteur d'un texte (ou du nom d'un fichier) est celui du document dont l'identifiant y figure."""

    def __init__(self, vecteurs):
        self.vecteurs = vecteurs
        self.dimension = len(next(iter(vecteurs.values())))
        self.appels = 0

    def _vecteur(self, texte):
        self.appels += 1
        texte = str(texte)
        doc_id = max((d for d in self.vecteurs if d in texte), key=len, default=None)
        if doc_id is None:
            return np.ones(self.dimension) / np.sqrt(self.dimension)
        return self.vecteurs[doc_id]

    def encoder(self, textes):
        return np.array([self._vecteur(t) for t in textes])

    def encoder_textes(self, textes):
        return self.encoder(textes)

    def encoder_images(self, chemins):
        return self.encoder([str(c) for c in chemins])


@pytest.fixture(scope="module")
def documents():
    return {d.document_id: d for d in lire_inventaire("corpus")}


@pytest.fixture
def moteur(documents):
    ids = list(documents)
    base = np.eye(len(ids))
    vecteurs = {doc_id: base[i] for i, doc_id in enumerate(ids)}
    client = QdrantClient(":memory:")
    for collection in (COLLECTION_TEXTE, COLLECTION_IMAGES):
        client.create_collection(collection, vectors_config=models.VectorParams(
            size=len(ids), distance=models.Distance.COSINE))
        client.upsert(collection, [models.PointStruct(
            id=i, vector=vecteurs[doc_id].tolist(),
            payload={"passage_id": f"{doc_id}:0", "document_id": doc_id,
                     "titre": documents[doc_id].titre, "version": documents[doc_id].version,
                     "page": 1, "type_element": "page_texte", "contenu": f"contenu {doc_id}",
                     "fichier_image": None,
                     "groupes_acces": list(documents[doc_id].groupes_acces)})
            for i, doc_id in enumerate(ids)])
    texte, image = FauxEncodeur(vecteurs), FauxEncodeur(vecteurs)
    m = Moteur(client=client, encodeur_texte=texte, encodeur_image=image)
    yield m, texte, image, vecteurs
    m.fermer()


def test_question_ciblant_un_document_interdit(moteur, documents):
    m, _, _, vecteurs = moteur
    cible = "manuel_ge_c"
    assert "techniciens_pompes" not in documents[cible].groupes_acces
    sans_filtre = m.client.query_points(collection_name=COLLECTION_TEXTE,
                                        query=vecteurs[cible].tolist(), limit=1).points[0]
    assert sans_filtre.payload["document_id"] == cible          # le test est bien discriminant
    for configuration in ("texte", "texte_images"):
        resultats = m.rechercher("tech_pompes_01", f"Que dit {cible} ?", configuration=configuration)
        assert resultats
        assert cible not in {r.document_id for r in resultats}
        assert all("techniciens_pompes" in documents[r.document_id].groupes_acces for r in resultats)


def test_photo_d_un_document_interdit(moteur, documents, tmp_path):
    m, _, _, _ = moteur
    photo = tmp_path / "manuel_ge_c.jpg"
    photo.write_bytes(b"x")
    resultats = m.rechercher("tech_pompes_01", "Que signifie ce voyant ?", photo=photo)
    assert resultats
    assert all("techniciens_pompes" in documents[r.document_id].groupes_acces for r in resultats)


def test_utilisateur_inconnu_aucun_encodage_ni_requete(moteur):
    m, texte, image, _ = moteur
    with pytest.raises(AccesRefuse):
        m.rechercher("inconnu", "manuel_ge_c")
    assert texte.appels == 0 and image.appels == 0              # refus avant toute recherche


def test_responsable_retrouve_le_document_ciblé(moteur):
    m, _, _, _ = moteur
    resultats = m.rechercher("resp_01", "Que dit manuel_ge_c ?")
    assert resultats[0].document_id == "manuel_ge_c"


def test_configuration_texte_n_utilise_que_l_index_texte(moteur):
    m, _, _, _ = moteur
    resultats = m.rechercher("resp_01", "Que dit manuel_pompe_a ?", configuration="texte")
    assert all(set(r.listes) == {"texte"} for r in resultats)