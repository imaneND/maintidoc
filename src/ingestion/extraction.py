"""Extraction du texte, des tableaux et des figures d'un document du corpus."""
from __future__ import annotations

import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from src.ingestion.inventaire import Document, lire_inventaire
from src.ingestion.ocr import ocr_pdf

SEUIL_TEXTE = 20            # caractères minimum pour qu'une page compte comme "avec texte"
MAX_TRACES_TABLEAUX = 500   # au-delà, la page est un dessin : pas de détection de tableaux
TAILLE_MIN_IMAGE = 64       # pixels : ignore icônes et filets
TAILLE_MIN_FIGURE = 40      # points : taille minimale d'un groupe de tracés
DPI_FIGURES = 150
DISTANCE_LEGENDE = 80       # points : écart maximal entre une image et sa légende


@dataclass(frozen=True)
class Element:
    """Un élément recherchable extrait d'un document."""
    element_id: str
    document_id: str
    type: str                    # page_texte | page_ocr | tableau | image | figure
    page: int
    index: int
    contenu: str                 # texte, tableau en texte, ou légende de la figure
    fichier_image: Path | None   # image enregistrée (None pour le texte et les tableaux)


def _id(document_id: str, type_: str, page: int, index: int) -> str:
    return f"{document_id}:{type_}:{page}:{index}"


def _tableaux(page, nb_traces: int) -> list[str]:
    """Tableaux de la page, sous forme de texte (cellules séparées par ' | ')."""
    if nb_traces > MAX_TRACES_TABLEAUX:
        return []
    sorties = []
    for tab in page.find_tables().tables:
        lignes = [[(c or "").strip().replace("\n", " ") for c in ligne] for ligne in tab.extract()]
        if len(lignes) < 2 or len(lignes[0]) < 2:
            continue
        texte = "\n".join(" | ".join(ligne) for ligne in lignes)
        premieres = [l[0] for l in lignes if l[0]]
        if ". . ." in texte or (premieres and all(re.fullmatch(r"[a-z]\.", c) for c in premieres)):
            continue    # table des figures ou liste d'objectifs : pas un vrai tableau
        sorties.append(texte)
    return sorties


def _legendes(page) -> list[dict]:
    """Vraies légendes 'Figure N titre' de la page (exclut la table des figures)."""
    if "LIST OF FIGURES" in page.get_text():
        return []       # page de table des figures, même sans pointillés
    legendes = []
    for bloc in page.get_text("blocks"):
        texte = " ".join(bloc[4].split())
        if ". . ." in texte or len(texte) > 160 or not re.match(r"^Figure\s+\d", texte):
            continue
        # une même ligne peut porter plusieurs légendes (ex. figures 21 et 22)
        for morceau in re.split(r"(?=Figure\s+\d+(?:\.\d+)?\s)", texte):
            m = re.match(r"^Figure\s+(\d+(?:\.\d+)?)\s+(.+)$", morceau.strip())
            if m and not re.match(r"[a-z]", m.group(2)):   # une phrase ("Figure 5 shows…") n'est pas une légende
                legendes.append({"numero": m.group(1), "titre": m.group(2),
                                 "bbox": pymupdf.Rect(bloc[:4])})
    return legendes


def _legende_sous_image(page, xref, legendes: list[dict], utilisees: set):
    """Légende placée juste sous l'image ; la marque comme utilisée."""
    for r in page.get_image_rects(xref):
        for k, l in enumerate(legendes):
            b = l["bbox"]
            if k in utilisees:
                continue
            if 0 <= b.y0 - r.y1 < DISTANCE_LEGENDE and b.x0 < r.x1 and b.x1 > r.x0:
                utilisees.add(k)
                return l
    return None


def _regrouper(rects, tol: float = 3) -> list:
    """Fusionne les rectangles qui se touchent (à tol points près) en groupes."""
    groupes = []
    for r in rects:
        boite = pymupdf.Rect(r.x0 - tol, r.y0 - tol, r.x1 + tol, r.y1 + tol)
        changement = True
        while changement:
            changement = False
            restants = []
            for g in groupes:
                if g.intersects(boite):
                    boite.include_rect(g)
                    changement = True
                else:
                    restants.append(g)
            groupes = restants
        groupes.append(boite)
    return groupes


def _figures_page(page, legendes: list[dict], traces: list, dossier: Path, num: int):
    """Découpe chaque figure vectorielle de la page ; renvoie [(légende, fichier)]."""
    sorties = []
    for l in legendes:
        cap = l["bbox"]
        haut = max([m["bbox"].y1 for m in legendes if m["bbox"].y1 < cap.y0 - 1], default=0)

        rects = []
        for d in traces:
            r = d["rect"]
            if r.height < 3 and r.width > 300:       # filets horizontaux (en-tête, pied)
                continue
            if r.y1 > cap.y0 + 2 or r.y0 < haut:     # hors zone au-dessus de la légende
                continue
            rects.append(r)

        gros = [g for g in _regrouper(rects)
                if g.width > TAILLE_MIN_FIGURE and g.height > TAILLE_MIN_FIGURE]
        gros.sort(key=lambda g: g.x0)

        # légendes sur la même ligne : un groupe de tracés par figure, de gauche à droite
        voisines = [m for m in legendes if m["bbox"] == cap]
        if len(voisines) > 1 and len(gros) == len(voisines):
            gros = [gros[voisines.index(l)]]

        if gros:
            x0, y0 = min(g.x0 for g in gros), min(g.y0 for g in gros)
            x1, y1 = max(g.x1 for g in gros), max(g.y1 for g in gros)
        else:                                        # aucun groupe trouvé : repli
            x0, y0, x1, y1 = page.rect.x0, haut, page.rect.x1, cap.y0

        clip = pymupdf.Rect(x0 - 3, y0 - 3, x1 + 3, cap.y1 + 3) & page.rect
        fichier = dossier / f"page_{num:03d}_figure_{l['numero']}.png"
        page.get_pixmap(clip=clip, dpi=DPI_FIGURES).save(fichier)
        sorties.append((l, fichier))
    return sorties


def extraire_pdf_texte(doc: Document, sortie_dir) -> list[Element]:
    """PDF avec couche texte : texte par page, tableaux, images intégrées, figures vectorielles."""
    dossier = Path(sortie_dir) / doc.document_id
    dossier.mkdir(parents=True, exist_ok=True)
    elements: list[Element] = []

    with pymupdf.open(doc.chemin) as pdf:
        for num, page in enumerate(pdf, start=1):
            traces = page.get_drawings()

            texte = page.get_text("text", sort=True).strip()
            if len(texte) >= SEUIL_TEXTE:
                elements.append(Element(_id(doc.document_id, "page_texte", num, 0),
                                        doc.document_id, "page_texte", num, 0, texte, None))

            for i, tableau in enumerate(_tableaux(page, len(traces))):
                elements.append(Element(_id(doc.document_id, "tableau", num, i),
                                        doc.document_id, "tableau", num, i, tableau, None))

            legendes = _legendes(page)
            utilisees: set[int] = set()
            nb_images, nb_figures = 0, 0

            # 1) images intégrées ; si une légende est juste dessous, c'est une figure
            vues = set()
            for info in page.get_images(full=True):
                xref = info[0]
                if xref in vues:
                    continue
                vues.add(xref)
                img = pdf.extract_image(xref)
                if not img or min(img["width"], img["height"]) < TAILLE_MIN_IMAGE:
                    continue
                fichier = dossier / f"page_{num:03d}_image_{xref}.{img['ext']}"
                fichier.write_bytes(img["image"])

                legende = _legende_sous_image(page, xref, legendes, utilisees)
                if legende:
                    elements.append(Element(_id(doc.document_id, "figure", num, nb_figures),
                                            doc.document_id, "figure", num, nb_figures,
                                            f"Figure {legende['numero']} {legende['titre']}", fichier))
                    nb_figures += 1
                else:
                    elements.append(Element(_id(doc.document_id, "image", num, nb_images),
                                            doc.document_id, "image", num, nb_images, "", fichier))
                    nb_images += 1

            # 2) légendes restantes : figures vectorielles (DOE)
            restantes = [l for k, l in enumerate(legendes) if k not in utilisees]
            if restantes:
                for l, fichier in _figures_page(page, restantes, traces, dossier, num):
                    elements.append(Element(_id(doc.document_id, "figure", num, nb_figures),
                                            doc.document_id, "figure", num, nb_figures,
                                            f"Figure {l['numero']} {l['titre']}", fichier))
                    nb_figures += 1
    return elements


def extraire_pdf_ocr(doc: Document, sortie_dir) -> list[Element]:
    """PDF scanné : texte lu par OCR ; la page entière est conservée comme image."""
    dossier = Path(sortie_dir) / doc.document_id
    dossier.mkdir(parents=True, exist_ok=True)
    return [Element(_id(doc.document_id, "page_ocr", num, 0), doc.document_id,
                    "page_ocr", num, 0, texte, fichier)
            for num, texte, fichier in ocr_pdf(doc.chemin, dossier)]


def extraire_image(doc: Document) -> list[Element]:
    """Photo : l'original est conservé tel quel ; le titre de l'inventaire sert de description."""
    return [Element(_id(doc.document_id, "image", 1, 0), doc.document_id,
                    "image", 1, 0, doc.titre, doc.chemin)]


def extraire_document(doc: Document, sortie_dir) -> list[Element]:
    if doc.strategie == "pdf_texte":
        return extraire_pdf_texte(doc, sortie_dir)
    if doc.strategie == "pdf_ocr":
        return extraire_pdf_ocr(doc, sortie_dir)
    if doc.strategie == "image":
        return extraire_image(doc)
    raise NotImplementedError(f"Stratégie inconnue : {doc.strategie}")


if __name__ == "__main__":
    corpus, sortie = Path(sys.argv[1]), Path(sys.argv[2])
    ids = set(sys.argv[3:])        # optionnel : restreindre à quelques document_id
    documents = [d for d in lire_inventaire(corpus) if not ids or d.document_id in ids]

    total = Counter()
    for d in documents:
        elements = extraire_document(d, sortie)
        comptes = Counter(e.type for e in elements)
        total.update(comptes)
        print(f"{d.document_id:28} " + ", ".join(f"{k} {v}" for k, v in sorted(comptes.items())))
    print("\nTotal :", dict(total))