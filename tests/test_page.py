"""Tests de l'ouverture protégée d'une page de texte (sans PostgreSQL : source de passages simulée)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.acces.controle import PageIntrouvable, lire_page
from src.acces.utilisateurs import AccesRefuse, charger_utilisateurs
from src.api.main import app, get_documents, get_moteur, get_passages
from src.ingestion.inventaire import lire_inventaire


class FausseSourcePassages:
    """Toutes les pages 1 et 2 existent ; on note chaque lecture pour vérifier le contrôle préalable."""

    def __init__(self):
        self.appels = []

    def texte_page(self, document_id, page):
        self.appels.append((document_id, page))
        if page not in (1, 2):
            return []
        return [{"passage_id": f"{document_id}:page_texte:{page}:0:0", "type_element": "page_texte",
                 "contenu": f"texte de {document_id} page {page}", "fichier_image": None}]


@pytest.fixture(scope="module")
def utilisateurs():
    return charger_utilisateurs("config/utilisateurs.yaml")


@pytest.fixture(scope="module")
def documents():
    return {d.document_id: d for d in lire_inventaire("corpus")}


def test_page_refusee_sans_aucune_lecture(utilisateurs, documents):
    source = FausseSourcePassages()
    with pytest.raises(AccesRefuse):
        lire_page(utilisateurs["tech_pompes_01"], "manuel_ge_c", 1, documents, source)
    assert source.appels == []


def test_page_autorisee(utilisateurs, documents):
    elements = lire_page(utilisateurs["resp_01"], "manuel_ge_c", 1, documents, FausseSourcePassages())
    assert elements[0]["contenu"] == "texte de manuel_ge_c page 1"


def test_page_inexistante(utilisateurs, documents):
    with pytest.raises(PageIntrouvable):
        lire_page(utilisateurs["resp_01"], "manuel_ge_c", 99, documents, FausseSourcePassages())


def test_document_inexistant_refuse_sans_lecture(utilisateurs, documents):
    source = FausseSourcePassages()
    with pytest.raises(AccesRefuse):
        lire_page(utilisateurs["resp_01"], "document_inexistant", 1, documents, source)
    assert source.appels == []


@pytest.fixture
def client(utilisateurs, documents):
    source = FausseSourcePassages()
    app.dependency_overrides[get_moteur] = lambda: SimpleNamespace(utilisateurs=utilisateurs)
    app.dependency_overrides[get_documents] = lambda: documents
    app.dependency_overrides[get_passages] = lambda: source
    yield TestClient(app), source
    app.dependency_overrides.clear()


def test_api_page_refusee_hors_groupe(client):
    c, source = client
    r = c.get("/page", params={"utilisateur": "tech_pompes_01", "document_id": "manuel_ge_c", "page": 1})
    assert r.status_code == 403 and source.appels == []


def test_api_utilisateur_inconnu(client):
    c, _ = client
    r = c.get("/page", params={"utilisateur": "inconnu", "document_id": "manuel_pompe_a", "page": 1})
    assert r.status_code == 403


def test_api_page_autorisee(client):
    c, _ = client
    r = c.get("/page", params={"utilisateur": "resp_01", "document_id": "manuel_ge_c", "page": 1})
    assert r.status_code == 200
    assert r.json()["elements"][0]["contenu"] == "texte de manuel_ge_c page 1"


def test_api_page_inexistante_404(client):
    c, _ = client
    r = c.get("/page", params={"utilisateur": "resp_01", "document_id": "manuel_ge_c", "page": 99})
    assert r.status_code == 404


def test_api_document_interdit_page_inexistante_reste_403(client):
    c, source = client
    r = c.get("/page", params={"utilisateur": "tech_pompes_01", "document_id": "manuel_ge_c", "page": 99})
    assert r.status_code == 403 and source.appels == []


def test_api_page_invalide_422(client):
    c, _ = client
    r = c.get("/page", params={"utilisateur": "resp_01", "document_id": "manuel_ge_c", "page": 0})
    assert r.status_code == 422