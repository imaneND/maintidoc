"""Benchmark des encodeurs texte-image : la bonne figure arrive-t-elle dans le top 5 ?

Usage : python -m scripts.benchmark_clip
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import psutil

from src.indexation.encodeurs import ENCODEURS_IMAGE, creer_encodeur_image

TYPES_VISUELS = {"figure", "image", "page_ocr"}
COMPOSANT = "Encodeur texte-image"
COLONNES = ["composant", "option", "qualite", "temps", "memoire", "licence", "decision"]
LICENCES = {
    "clip_st": ("clip-ViT-B-32-multilingual-v1",
                "Apache 2.0 (fiche du modèle texte) ; image : clip-ViT-B-32, "
                "licence non précisée sur sa fiche (à vérifier)"),
    "openclip": ("xlm-roberta-base-ViT-B-32 (laion5b_s13b_b90k)", "MIT (fiche du modèle)"),
}


def charger_images(chemin) -> list[dict]:
    images = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            p = json.loads(ligne)
            if p["type_element"] in TYPES_VISUELS and p["fichier_image"]:
                images.append({"document_id": p["document_id"], "page": p["page"],
                               "fichier": p["fichier_image"]})
    return images


def charger_questions(chemin) -> list[dict]:
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return [{**l, "page": int(l["page"])} for l in csv.DictReader(f)]


def valider(questions, images) -> list[str]:
    existantes = {(i["document_id"], i["page"]) for i in images}
    return [f"{q['question_id']} : aucune image pour {q['document_id']} page {q['page']}"
            for q in questions if (q["document_id"], q["page"]) not in existantes]


def worker(cle, passages, questions_csv, sortie) -> None:
    """Évalue un encodeur (appelé dans un processus séparé)."""
    images, questions = charger_images(passages), charger_questions(questions_csv)

    t = time.perf_counter()
    enc = creer_encodeur_image(cle)
    t_charge = time.perf_counter() - t

    t = time.perf_counter()
    vecteurs_images = enc.encoder_images([i["fichier"] for i in images])
    t_images = time.perf_counter() - t

    t = time.perf_counter()
    vecteurs_q = enc.encoder_textes([q["question"] for q in questions])
    t_requetes = time.perf_counter() - t

    sim = vecteurs_q @ vecteurs_images.T
    rangs = []
    for k, q in enumerate(questions):
        ordre = np.argsort(-sim[k])
        rangs.append(next((r for r, idx in enumerate(ordre, start=1)
                           if images[idx]["document_id"] == q["document_id"]
                           and images[idx]["page"] == q["page"]), None))

    Path(sortie).write_text(json.dumps({
        "nom": enc.nom, "dimension": enc.dimension, "nb_images": len(images),
        "t_charge": t_charge, "t_images": t_images, "t_requetes": t_requetes,
        "rangs": rangs}), encoding="utf-8")


def lancer(cle, args) -> dict:
    """Lance le worker dans un processus neuf et mesure son pic de mémoire."""
    sortie, journal = Path("data") / f"benchmark_{cle}.json", Path("data") / f"benchmark_{cle}.log"
    cmd = [sys.executable, "-m", "scripts.benchmark_clip", "--worker", cle,
           "--passages", args.passages, "--questions", args.questions, "--sortie", str(sortie)]
    pic = 0
    with open(journal, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        ps = psutil.Process(proc.pid)
        while proc.poll() is None:
            try:
                pic = max(pic, ps.memory_info().rss
                          + sum(c.memory_info().rss for c in ps.children(recursive=True)))
            except psutil.Error:
                pass
            time.sleep(0.2)
    if proc.returncode != 0:
        fin = journal.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
        sys.exit(f"Échec de {cle} (code {proc.returncode}). Fin du journal :\n" + "\n".join(fin))
    res = json.loads(sortie.read_text(encoding="utf-8"))
    res["pic_mo"] = pic / 1024 ** 2
    return res


def metriques(rangs) -> tuple[int, float]:
    return (sum(1 for r in rangs if r and r <= 5),
            sum(1 / r for r in rangs if r and r <= 10) / len(rangs))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--passages", default="data/passages.jsonl")
    p.add_argument("--questions", default="eval/questions_figures.csv")
    p.add_argument("--benchmark", default="eval/benchmark_outils.csv")
    p.add_argument("--details", default="eval/resultats_benchmark_clip.csv")
    p.add_argument("--worker")
    p.add_argument("--sortie")
    args = p.parse_args()

    if args.worker:
        worker(args.worker, args.passages, args.questions, args.sortie)
        return

    images, questions = charger_images(args.passages), charger_questions(args.questions)
    erreurs = valider(questions, images)
    if erreurs:
        sys.exit("Questions invalides :\n" + "\n".join(erreurs))
    print(f"{len(questions)} questions, {len(images)} images candidates\n")

    resultats = {}
    for cle in ENCODEURS_IMAGE:
        print(f"Évaluation de {cle}…", flush=True)
        resultats[cle] = lancer(cle, args)

    nouvelles = []
    for cle, r in resultats.items():
        hits, mrr = metriques(r["rangs"])
        n = len(questions)
        total = r["t_charge"] + r["t_images"] + r["t_requetes"]
        print(f"\n{r['nom']}\n  top 5 : {hits}/{n} | MRR@10 : {mrr:.2f} | "
              f"temps : {total:.0f} s | pic mémoire : {r['pic_mo']:.0f} Mo")
        nouvelles.append({
            "composant": COMPOSANT, "option": LICENCES[cle][0],
            "qualite": f"{hits} figures attendues dans le top 5 sur {n} "
                       f"({r['nb_images']} images candidates)",
            "temps": f"{total:.0f} s (chargement {r['t_charge']:.0f} s, "
                     f"{r['nb_images']} images {r['t_images']:.0f} s, CPU)",
            "memoire": f"{r['pic_mo']:.0f} Mo (pic)", "licence": LICENCES[cle][1],
            "decision": "À décider"})

    chemin = Path(args.benchmark)
    lignes = []
    if chemin.is_file():
        with open(chemin, encoding="utf-8-sig", newline="") as f:
            lignes = [l for l in csv.DictReader(f) if l["composant"] != COMPOSANT]
    with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLONNES)
        w.writeheader()
        w.writerows(lignes + nouvelles)

    with open(args.details, "w", encoding="utf-8-sig", newline="") as f:
        cles = list(resultats)
        w = csv.writer(f)
        w.writerow(["question_id", "question", "document_id", "page"]
                   + [c for k in cles for c in (f"rang_{k}", f"top5_{k}")])
        for i, q in enumerate(questions):
            ligne = [q["question_id"], q["question"], q["document_id"], q["page"]]
            for k in cles:
                r = resultats[k]["rangs"][i]
                ligne += [r if r else "", "oui" if r and r <= 5 else "non"]
            w.writerow(ligne)
    print(f"\nÉcrit : {chemin} et {args.details}")


if __name__ == "__main__":
    main()