"""Tests de l'API : refus d'accès, photo, ouverture d'image protégée."""
import pytest
from fastapi.testclient import TestClient

from src.acces.utilisateurs import charger_utilisateurs, obtenir_utilisateur
from src.api.main import app, get_documents, get_extraits_dir, get_moteur
from src.ingestion.inventaire import lire_inventaire
from src.recherche.recherche import Resultat


class FauxMoteur:
    def __init__(self):
        self.utilisateurs = charger_utilisateurs("config/utilisateurs.yaml")
        self.photos_recues = []

    def rechercher(self, utilisateur_id, question, photo=None, k=5, configuration="texte_images"):
        obtenir_utilisateur(utilisateur_id, self.utilisateurs)
        if not question.strip():
            raise ValueError("La question ne peut pas être vide.")
        self.photos_recues.append(photo is not None and photo.is_file())
        return [Resultat(passage_id="manuel_pompe_a:tableau:4:0:0", document_id="manuel_pompe_a",
                         titre="t", version="v1", page=4, type_element="tableau",
                         extrait="Couple 35 N·m", fichier_image="data/extraits/x.png",
                         score=0.0164, listes={"texte": (1, 0.6)})]


@pytest.fixture
def ctx(tmp_path):
    moteur = FauxMoteur()
    documents = {d.document_id: d for d in lire_inventaire("corpus")}
    extraits = tmp_path / "extraits"
    app.dependency_overrides[get_moteur] = lambda: moteur
    app.dependency_overrides[get_documents] = lambda: documents
    app.dependency_overrides[get_extraits_dir] = lambda: str(extraits)
    yield TestClient(app), moteur, extraits
    app.dependency_overrides.clear()


def _fichier(extraits, document_id, nom="page_005_image_7.png"):
    f = extraits / document_id / nom
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"png")
    return f


def test_utilisateur_inconnu_refuse(ctx):
    client, _, _ = ctx
    r = client.post("/search", data={"utilisateur": "inconnu", "question": "couple de serrage"})
    assert r.status_code == 403
    assert "Accès refusé" in r.json()["detail"]


def test_recherche_valide(ctx):
    client, _, _ = ctx
    r = client.post("/search", data={"utilisateur": "tech_pompes_01", "question": "couple de serrage"})
    assert r.status_code == 200
    premier = r.json()["resultats"][0]
    assert premier["document_id"] == "manuel_pompe_a" and premier["page"] == 4
    assert premier["image_url"].startswith("/image?")


def test_question_vide_et_configuration_invalide(ctx):
    client, _, _ = ctx
    assert client.post("/search", data={"utilisateur": "resp_01", "question": "  "}).status_code == 422
    assert client.post("/search", data={"utilisateur": "resp_01", "question": "x",
                                        "configuration": "inconnue"}).status_code == 422


def test_photo_transmise_au_moteur(ctx):
    client, moteur, _ = ctx
    r = client.post("/search", data={"utilisateur": "tech_pompes_01", "question": "ce voyant ?"},
                    files={"photo": ("p.jpg", b"x", "image/jpeg")})
    assert r.status_code == 200 and moteur.photos_recues == [True]
    r = client.post("/search", data={"utilisateur": "tech_pompes_01", "question": "ce voyant ?"},
                    files={"photo": ("p.exe", b"x", "application/octet-stream")})
    assert r.status_code == 422


def test_image_refusee_hors_groupe(ctx):
    client, _, extraits = ctx
    f = _fichier(extraits, "manuel_ge_c")
    r = client.get("/image", params={"utilisateur": "tech_pompes_01",
                                     "document_id": "manuel_ge_c", "fichier": str(f)})
    assert r.status_code == 403


def test_image_autorisee_pour_le_responsable(ctx):
    client, _, extraits = ctx
    f = _fichier(extraits, "manuel_ge_c")
    r = client.get("/image", params={"utilisateur": "resp_01",
                                     "document_id": "manuel_ge_c", "fichier": str(f)})
    assert r.status_code == 200 and r.content == b"png"


def test_fichier_d_un_autre_document_refuse(ctx):
    client, _, extraits = ctx
    f = _fichier(extraits, "manuel_pompe_a")
    r = client.get("/image", params={"utilisateur": "resp_01",
                                     "document_id": "manuel_ge_c", "fichier": str(f)})
    assert r.status_code == 403


def test_image_utilisateur_inconnu(ctx):
    client, _, extraits = ctx
    f = _fichier(extraits, "manuel_pompe_a")
    r = client.get("/image", params={"utilisateur": "inconnu",
                                     "document_id": "manuel_pompe_a", "fichier": str(f)})
    assert r.status_code == 403