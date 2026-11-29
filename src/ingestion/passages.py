"""Découpage des éléments extraits en passages recherchables."""
from __future__ import annotations

import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from src.ingestion.extraction import Element, extraire_document
from src.ingestion.inventaire import lire_inventaire

TAILLE_PASSAGE = 1000       # caractères visés par passage (pages longues)
CHEVAUCHEMENT = 150         # caractères repris d'un passage au suivant
SEUIL_PAGE_ENTIERE = 1500   # en dessous, la page reste un seul passage
TYPES_DECOUPES = {"page_texte", "page_ocr"}
SEPARATEURS = ["\n\n", "\n", ". ", " "]


@dataclass(frozen=True)
class Passage:
    passage_id: str
    element_id: str
    document_id: str
    type: str                  # type de l'élément d'origine
    page: int
    contenu: str
    fichier_image: Path | None


def _morceaux(texte: str, taille: int, separateurs: list[str]) -> list[str]:
    """Coupe le texte en morceaux de taille <= taille, en préférant les fins de paragraphe."""
    if len(texte) <= taille:
        return [texte]
    if not separateurs:
        return [texte[i:i + taille] for i in range(0, len(texte), taille)]
    sep, reste = separateurs[0], separateurs[1:]
    morceaux = []
    for partie in texte.split(sep):
        if not partie.strip():
            continue
        if len(partie) <= taille:
            morceaux.append(partie)
        else:
            morceaux.extend(_morceaux(partie, taille, reste))
    return morceaux


def decouper(texte: str, taille: int = TAILLE_PASSAGE, chevauchement: int = CHEVAUCHEMENT,
             seuil_entier: int = SEUIL_PAGE_ENTIERE) -> list[str]:
    """Une page courte reste entière ; une page longue est coupée avec chevauchement."""
    texte = texte.strip()
    if len(texte) <= seuil_entier:
        return [texte]

    passages, courant = [], ""
    for m in _morceaux(texte, taille, SEPARATEURS):
        if courant and len(courant) + 1 + len(m) > taille:
            passages.append(courant)
            queue = courant[-chevauchement:]
            if " " in queue:                       # le chevauchement commence à un mot entier
                queue = queue[queue.find(" ") + 1:]
            courant = queue
        courant = f"{courant}\n{m}" if courant else m
    if courant.strip():
        passages.append(courant)
    return passages


def vers_passages(elements: list[Element]) -> list[Passage]:
    passages = []
    for e in elements:
        if e.type in TYPES_DECOUPES and e.contenu.strip():
            morceaux = decouper(e.contenu)
        else:
            morceaux = [e.contenu]          # tableau, figure, image : un seul passage
        for k, m in enumerate(morceaux):
            passages.append(Passage(f"{e.element_id}:{k}", e.element_id, e.document_id,
                                    e.type, e.page, m, e.fichier_image))
    return passages


if __name__ == "__main__":
    corpus, sortie = Path(sys.argv[1]), Path(sys.argv[2])
    ids = set(sys.argv[3:])
    documents = [d for d in lire_inventaire(corpus) if not ids or d.document_id in ids]

    total, plus_long, pages_coupees = Counter(), 0, 0
    for d in documents:
        elements = extraire_document(d, sortie)
        passages = vers_passages(elements)
        total.update(p.type for p in passages)
        pages_coupees += len(passages) - len(elements)
        plus_long = max([plus_long] + [len(p.contenu) for p in passages if p.type in TYPES_DECOUPES])
        print(f"{d.document_id:28} {len(elements):4} éléments -> {len(passages):4} passages")
    print("\nPassages par type :", dict(total))
    print("Passages ajoutés par le découpage :", pages_coupees)
    print("Plus long passage de texte (caractères) :", plus_long)