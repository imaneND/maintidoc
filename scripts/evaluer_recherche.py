"""Évaluation de la recherche : jeu de questions, deux configurations, Recall@5 et MRR@10.

Usage : python scripts/evaluer_recherche.py
Fermer l'API et Streamlit avant : le mode local de Qdrant ne tolère probablement qu'un seul programme.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.inventaire import lire_inventaire
from src.recherche.recherche import CONFIGURATIONS, Moteur

K_MAX = 10          # profondeur de la liste (MRR@10)
K_RECALL = 5        # Recall@5
MOTIF_ELEMENT = re.compile(r"^(\S+)\s+p\.(\d+)$")


def lire_questions(chemin) -> list[dict]:
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def analyser_attendus(texte: str):
    """'doc p.N ; doc p.N' -> {(doc, N)} ; 'aucun (accès refusé)' -> None."""
    texte = texte.strip()
    if texte.lower().startswith("aucun"):
        return None
    elements = set()
    for morceau in texte.split(";"):
        m = MOTIF_ELEMENT.match(morceau.strip())
        if not m:
            raise ValueError(f"élément attendu illisible : {morceau.strip()!r}")
        elements.add((m.group(1), int(m.group(2))))
    return elements


def valider(questions, documents, utilisateurs, base_photos: Path) -> list[str]:
    erreurs = []
    for q in questions:
        qid = q["question_id"]
        if q["utilisateur"] not in utilisateurs:
            erreurs.append(f"{qid} : utilisateur inconnu {q['utilisateur']!r}")
        if q["photo"] and not (base_photos / q["photo"]).is_file():
            erreurs.append(f"{qid} : photo introuvable {base_photos / q['photo']}")
        try:
            attendus = analyser_attendus(q["elements_attendus"])
        except ValueError as e:
            erreurs.append(f"{qid} : {e}")
            continue
        for doc, page in attendus or ():
            if doc not in documents:
                erreurs.append(f"{qid} : document inconnu {doc!r}")
            elif not 1 <= page <= documents[doc].nb_pages:
                erreurs.append(f"{qid} : page {page} hors du document {doc} ({documents[doc].nb_pages} pages)")
    return erreurs


def rang(resultats, attendus):
    for i, r in enumerate(resultats, start=1):
        if (r.document_id, r.page) in attendus:
            return i
    return None


def interdits(resultats, utilisateur, documents) -> list[str]:
    return [r.document_id for r in resultats
            if not set(utilisateur.groupes) & set(documents[r.document_id].groupes_acces)]


def premier(resultats) -> str:
    return f"{resultats[0].document_id} p.{resultats[0].page} ({resultats[0].type_element})" if resultats else ""


def moyenne(valeurs) -> float:
    return sum(valeurs) / len(valeurs) if valeurs else float("nan")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--questions", default="eval/questions_test.csv")
    p.add_argument("--corpus", default="corpus")
    p.add_argument("--resultats", default="eval/resultats_evaluation.csv")
    p.add_argument("--metriques", default="eval/metriques_evaluation.csv")
    args = p.parse_args()

    base_photos = Path(args.questions).parent
    questions = lire_questions(args.questions)
    documents = {d.document_id: d for d in lire_inventaire(args.corpus)}

    moteur = Moteur()
    erreurs = valider(questions, documents, moteur.utilisateurs, base_photos)
    if erreurs:
        moteur.fermer()
        sys.exit("Questions invalides :\n" + "\n".join(erreurs))
    print(f"{len(questions)} questions\n")

    lignes, rangs = [], {c: {} for c in CONFIGURATIONS}
    fuites = {c: [] for c in CONFIGURATIONS}
    durees = dict.fromkeys(CONFIGURATIONS, 0.0)
    try:
        for q in questions:
            attendus = analyser_attendus(q["elements_attendus"])
            photo = base_photos / q["photo"] if q["photo"] else None
            utilisateur = moteur.utilisateurs[q["utilisateur"]]
            ligne = {"question_id": q["question_id"], "type_question": q["type_question"],
                     "utilisateur": q["utilisateur"], "photo": q["photo"], "question": q["question"],
                     "elements_attendus": q["elements_attendus"]}
            for config in CONFIGURATIONS:
                debut = time.perf_counter()
                resultats = moteur.rechercher(q["utilisateur"], q["question"], photo, K_MAX, config)
                durees[config] += time.perf_counter() - debut
                if attendus is None:                                  # question d'accès
                    interdits_trouves = interdits(resultats, utilisateur, documents)
                    fuites[config].append(not interdits_trouves)
                    ligne[f"rang_{config}"] = ""
                    ligne[f"reussite_{config}"] = "sans fuite" if not interdits_trouves else "FUITE"
                else:
                    r = rang(resultats, attendus)
                    rangs[config][q["question_id"]] = r
                    ligne[f"rang_{config}"] = r or ""
                    ligne[f"reussite_{config}"] = "oui" if r and r <= K_RECALL else "non"
                ligne[f"premier_{config}"] = premier(resultats)
            lignes.append(ligne)
            print(f"{q['question_id']} {q['type_question']:15} "
                  + " | ".join(f"{c}: {ligne[f'reussite_{c}']}" for c in CONFIGURATIONS), flush=True)
    finally:
        moteur.fermer()

    avec_attendus = [q for q in questions if analyser_attendus(q["elements_attendus"]) is not None]
    synthese = []
    print("\n=== Résultats ===")
    for config in CONFIGURATIONS:
        r = [rangs[config][q["question_id"]] for q in avec_attendus]
        recall = moyenne([1.0 if x and x <= K_RECALL else 0.0 for x in r])
        mrr = moyenne([1 / x if x and x <= K_MAX else 0.0 for x in r])
        dans_top5 = sum(1 for x in r if x and x <= K_RECALL)
        synthese.append({"configuration": config, "recall_at_5": f"{recall:.2f}",
                         "mrr_at_10": f"{mrr:.2f}",
                         "top5": f"{dans_top5}/{len(r)}",
                         "acces_sans_fuite": f"{sum(fuites[config])}/{len(fuites[config])}",
                         "duree_s": f"{durees[config]:.0f}"})
        print(f"{config:13} Recall@5 {recall:.2f} ({dans_top5}/{len(r)}) | MRR@10 {mrr:.2f} | "
              f"accès sans fuite {sum(fuites[config])}/{len(fuites[config])} | {durees[config]:.0f} s")

    print("\nPar type de question (élément attendu dans le top 5) :")
    par_type = defaultdict(list)
    for q in avec_attendus:
        par_type[q["type_question"]].append(q["question_id"])
    for type_question, ids in par_type.items():
        print(f"  {type_question:15} " + " | ".join(
            f"{c}: {sum(1 for i in ids if rangs[c][i] and rangs[c][i] <= K_RECALL)}/{len(ids)}"
            for c in CONFIGURATIONS))

    echecs = [(l["question_id"], c) for l in lignes for c in CONFIGURATIONS
              if l["type_question"] != "acces" and l[f"reussite_{c}"] == "non"]
    print(f"\nÉchecs (hors accès) : {len(echecs)}")
    for qid, c in echecs:
        l = next(x for x in lignes if x["question_id"] == qid)
        print(f"  {qid} [{c}] attendu : {l['elements_attendus']} | rang : {l[f'rang_{c}'] or '>10'} "
              f"| premier : {l[f'premier_{c}']}")

    colonnes = (["question_id", "type_question", "utilisateur", "photo", "question", "elements_attendus"]
                + [f"{c}_{x}" for c in CONFIGURATIONS for x in ("rang", "reussite", "premier")])
    colonnes = [c.replace("texte_images_rang", "rang_texte_images") for c in colonnes]
    with open(args.resultats, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["question_id", "type_question", "utilisateur", "photo", "question", "elements_attendus"]
                   + [f"{x}_{c}" for c in CONFIGURATIONS for x in ("rang", "reussite", "premier")])
        for l in lignes:
            w.writerow([l[k] for k in ("question_id", "type_question", "utilisateur", "photo",
                                       "question", "elements_attendus")]
                       + [l[f"{x}_{c}"] for c in CONFIGURATIONS for x in ("rang", "reussite", "premier")])
    with open(args.metriques, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(synthese[0].keys()))
        w.writeheader()
        w.writerows(synthese)
    print(f"\nÉcrit : {args.resultats} et {args.metriques}")


if __name__ == "__main__":
    main()