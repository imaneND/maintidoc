"""Tests des droits d'accès lus dans PostgreSQL (ignorés si la base n'est pas disponible)."""
import pytest

from src.acces.controle import lire_fichier_image, verifier_acces_document
from src.acces.utilisateurs import AccesRefuse, charger_utilisateurs
from src.ingestion.inventaire import lire_inventaire
from src.stockage.postgres import DocumentsPostgres, connexion


@pytest.fixture(scope="module")
def droits():
    try:
        conn = connexion()
        n = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
    except Exception as erreur:
        pytest.skip(f"PostgreSQL indisponible : {erreur}")
    if n == 0:
        conn.close()
        pytest.skip("table documents vide : lancer scripts/charger_postgres.py")
    yield DocumentsPostgres(conn)
    conn.close()


@pytest.fixture(scope="module")
def utilisateurs():
    return charger_utilisateurs("config/utilisateurs.yaml")


def test_groupes_postgres_identiques_a_l_inventaire(droits):
    for d in lire_inventaire("corpus"):
        document = droits.get(d.document_id)
        assert document is not None, d.document_id
        assert set(document.groupes_acces) == set(d.groupes_acces), d.document_id


def test_technicien_pompes_refuse_sur_un_document_groupes(droits, utilisateurs):
    with pytest.raises(AccesRefuse):
        verifier_acces_document(utilisateurs["tech_pompes_01"], "manuel_ge_c", droits)


def test_responsable_autorise(droits, utilisateurs):
    document = verifier_acces_document(utilisateurs["resp_01"], "manuel_ge_c", droits)
    assert document.document_id == "manuel_ge_c"


def test_document_inexistant_refuse(droits, utilisateurs):
    with pytest.raises(AccesRefuse):
        verifier_acces_document(utilisateurs["resp_01"], "document_inexistant", droits)


def test_ouverture_image_selon_les_droits_postgres(droits, utilisateurs, tmp_path):
    fichier = tmp_path / "extraits" / "manuel_ge_c" / "page_005_image_7.png"
    fichier.parent.mkdir(parents=True)
    fichier.write_bytes(b"png")
    dossier = tmp_path / "extraits"
    with pytest.raises(AccesRefuse):
        lire_fichier_image(utilisateurs["tech_pompes_01"], "manuel_ge_c", fichier, droits, dossier)
    assert lire_fichier_image(utilisateurs["resp_01"], "manuel_ge_c", fichier, droits, dossier) == b"png"


def test_page_lue_dans_postgres(droits, utilisateurs):
    from src.acces.controle import lire_page
    from src.stockage.postgres import PassagesPostgres

    passages = PassagesPostgres(droits._conn)
    elements = lire_page(utilisateurs["resp_01"], "manuel_pompe_a", 4, droits, passages)
    assert any("35 N" in e["contenu"] for e in elements)      # tableau des couples, page 4
    with pytest.raises(AccesRefuse):
        lire_page(utilisateurs["tech_groupes_01"], "manuel_pompe_a", 4, droits, passages)    