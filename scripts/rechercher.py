"""Recherche en ligne de commande.

Usage : python scripts/rechercher.py --utilisateur tech_pompes_01 "question" [--photo p.jpg]
                                     [--configuration texte|texte_images] [-k 5]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.acces.utilisateurs import AccesRefuse
from src.recherche.recherche import CONFIGURATIONS, Moteur


def main() -> None:
    parser = argparse.ArgumentParser(description="Recherche multimodale MaintiDoc")
    parser.add_argument("question")
    parser.add_argument("--utilisateur", required=True)
    parser.add_argument("--photo")
    parser.add_argument("--configuration", choices=CONFIGURATIONS, default="texte_images")
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args()

    moteur = Moteur()
    try:
        resultats = moteur.rechercher(args.utilisateur, args.question, args.photo,
                                      args.k, args.configuration)
    except AccesRefuse as erreur:
        print(erreur)
        sys.exit(2)
    finally:
        moteur.fermer()

    print(f"\n{len(resultats)} résultats pour {args.utilisateur} ({args.configuration})\n")
    for i, r in enumerate(resultats, start=1):
        listes = ", ".join(f"{nom} #{rang} ({score})" for nom, (rang, score) in r.listes.items())
        print(f"{i}. {r.document_id} ({r.version}) | p.{r.page} | {r.type_element} | RRF {r.score:.4f}")
        print(f"   {r.extrait}")
        if r.fichier_image:
            print(f"   image : {r.fichier_image}")
        print(f"   listes : {listes}\n")


if __name__ == "__main__":
    main()