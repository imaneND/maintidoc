"""Lecture de l'inventaire du corpus et choix de la stratégie d'ingestion."""
from __future__ import annotations

import csv
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

COLONNES_OBLIGATOIRES = {
    "document_id", "fichier", "titre", "famille_equipement", "equipement_id",
    "type_document", "version", "nb_pages", "langue", "format", "groupe_acces",
}

# format déclaré dans l'inventaire -> stratégie d'ingestion
STRATEGIES = {"pdf_texte": "pdf_texte", "pdf_scanne": "pdf_ocr", "image": "image"}


def separer(valeur: str) -> tuple[str, ...]:
    """'a ; b' -> ('a', 'b')"""
    return tuple(v.strip() for v in valeur.split(";") if v.strip())


@dataclass(frozen=True)
class Document:
    document_id: str
    chemin: Path
    titre: str
    famille: str
    equipement_ids: tuple[str, ...]
    type_document: str
    version: str
    nb_pages: int
    langue: str
    format: str
    groupes_acces: tuple[str, ...]
    usage_test: str
    strategie: str


def lire_inventaire(corpus_dir) -> list[Document]:
    """Lit corpus_dir/inventaire.csv et renvoie un Document par ligne."""
    corpus_dir = Path(corpus_dir)
    with open(corpus_dir / "inventaire.csv", encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f)
        manquantes = COLONNES_OBLIGATOIRES - set(lecteur.fieldnames or [])
        if manquantes:
            raise ValueError(f"Colonnes manquantes dans l'inventaire : {sorted(manquantes)}")
        lignes = list(lecteur)

    documents = []
    for ligne in lignes:
        fmt = ligne["format"].strip()
        if fmt not in STRATEGIES:
            raise ValueError(f"{ligne['document_id']} : format inconnu « {fmt} »")
        documents.append(Document(
            document_id=ligne["document_id"].strip(),
            chemin=corpus_dir / ligne["fichier"].strip(),
            titre=ligne["titre"].strip(),
            famille=ligne["famille_equipement"].strip(),
            equipement_ids=separer(ligne["equipement_id"]),
            type_document=ligne["type_document"].strip(),
            version=ligne["version"].strip(),
            nb_pages=int(ligne["nb_pages"]),
            langue=ligne["langue"].strip(),
            format=fmt,
            groupes_acces=separer(ligne["groupe_acces"]),
            usage_test=ligne.get("usage_test", "").strip(),
            strategie=STRATEGIES[fmt],
        ))
    return documents


def valider(documents: list[Document], groupes_connus: set[str] | None = None) -> list[str]:
    """Renvoie la liste des anomalies (liste vide si tout est cohérent)."""
    anomalies = []
    for doc_id, n in Counter(d.document_id for d in documents).items():
        if n > 1:
            anomalies.append(f"{doc_id} : identifiant en double ({n} lignes)")
    for d in documents:
        if not d.chemin.is_file():
            anomalies.append(f"{d.document_id} : fichier manquant ({d.chemin})")
        if not d.groupes_acces:
            anomalies.append(f"{d.document_id} : aucun groupe d'accès")
        elif groupes_connus is not None:
            for g in d.groupes_acces:
                if g not in groupes_connus:
                    anomalies.append(f"{d.document_id} : groupe inconnu « {g} »")
    return anomalies


def _groupes_du_yaml(chemin: Path) -> set[str] | None:
    if not chemin.is_file():
        return None
    import yaml
    with open(chemin, encoding="utf-8") as f:
        return set(yaml.safe_load(f).get("groupes", []))


if __name__ == "__main__":
    corpus = Path(sys.argv[1] if len(sys.argv) > 1 else "corpus")
    docs = lire_inventaire(corpus)
    anomalies = valider(docs, _groupes_du_yaml(Path("config/utilisateurs.yaml")))

    print(f"{len(docs)} documents")
    print("Stratégies :", dict(Counter(d.strategie for d in docs)))
    print("Familles   :", dict(Counter(d.famille for d in docs)))
    print("Groupes    :", dict(Counter(g for d in docs for g in d.groupes_acces)))
    print("\nAnomalies :" if anomalies else "\nAucune anomalie.")
    for a in anomalies:
        print("-", a)