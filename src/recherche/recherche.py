"""Recherche multimodale : texte, visuelle, photo, fusion RRF ; filtre d'accès avant la requête."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.acces.utilisateurs import charger_utilisateurs, filtre_acces, obtenir_utilisateur
from src.indexation.encodeurs import EncodeurTexte, creer_encodeur_image
from src.indexation.qdrant_store import COLLECTION_IMAGES, COLLECTION_TEXTE, creer_client

K_RRF = 60              # constante de la fusion RRF
CANDIDATS = 20          # résultats gardés par liste avant la fusion
LONGUEUR_EXTRAIT = 200
CONFIGURATIONS = ("texte", "texte_images")


@dataclass(frozen=True)
class Resultat:
    passage_id: str
    document_id: str
    titre: str
    version: str
    page: int
    type_element: str
    extrait: str
    fichier_image: str | None     # miniature : image de la figure, de la page ou de la photo
    score: float                  # score RRF
    listes: dict                  # {liste: (rang dans la liste, score cosinus)}


def _extrait(payload: dict) -> str:
    texte = " ".join((payload.get("contenu") or payload.get("titre") or "").split())
    return texte[:LONGUEUR_EXTRAIT] + ("…" if len(texte) > LONGUEUR_EXTRAIT else "")


def fusion_rrf(listes: dict, k: int = 5, k_rrf: int = K_RRF) -> list[Resultat]:
    """Reciprocal Rank Fusion : score(passage) = somme de 1 / (k_rrf + rang) sur les listes."""
    cumul, details, payloads = {}, {}, {}
    for nom, points in listes.items():
        for rang, p in enumerate(points, start=1):
            cle = p.payload["passage_id"]
            cumul[cle] = cumul.get(cle, 0.0) + 1.0 / (k_rrf + rang)
            details.setdefault(cle, {})[nom] = (rang, round(float(p.score), 3))
            payloads.setdefault(cle, p.payload)
    ordre = sorted(cumul, key=lambda c: -cumul[c])[:k]
    return [Resultat(passage_id=c, document_id=payloads[c]["document_id"],
                     titre=payloads[c]["titre"], version=payloads[c]["version"],
                     page=payloads[c]["page"], type_element=payloads[c]["type_element"],
                     extrait=_extrait(payloads[c]), fichier_image=payloads[c].get("fichier_image"),
                     score=cumul[c], listes=details[c]) for c in ordre]


class Moteur:
    """Les modèles ne sont chargés qu'au premier usage."""

    def __init__(self, client=None, chemin_utilisateurs="config/utilisateurs.yaml",
                 encodeur_texte=None, encodeur_image=None):
        self.client = client or creer_client()
        self.utilisateurs = charger_utilisateurs(chemin_utilisateurs)
        self._encodeur_texte = encodeur_texte
        self._encodeur_image = encodeur_image

    @property
    def encodeur_texte(self):
        if self._encodeur_texte is None:
            self._encodeur_texte = EncodeurTexte()
        return self._encodeur_texte

    @property
    def encodeur_image(self):
        if self._encodeur_image is None:
            self._encodeur_image = creer_encodeur_image("openclip")
        return self._encodeur_image

    def _interroger(self, collection, vecteur, filtre):
        return self.client.query_points(
            collection_name=collection, query=vecteur.tolist(), query_filter=filtre,
            limit=CANDIDATS, with_payload=True).points

    def rechercher(self, utilisateur_id: str, question: str, photo=None, k: int = 5,
                   configuration: str = "texte_images") -> list[Resultat]:
        if configuration not in CONFIGURATIONS:
            raise ValueError(f"Configuration inconnue : {configuration!r} ({CONFIGURATIONS})")
        if not question or not question.strip():
            raise ValueError("La question ne peut pas être vide.")
        if photo is not None and not Path(photo).is_file():
            raise FileNotFoundError(f"Photo introuvable : {photo}")

        utilisateur = obtenir_utilisateur(utilisateur_id, self.utilisateurs)   # refus par défaut
        filtre = filtre_acces(utilisateur)    # construit avant toute recherche, passé à chaque requête

        listes = {"texte": self._interroger(
            COLLECTION_TEXTE, self.encodeur_texte.encoder([question])[0], filtre)}
        if configuration == "texte_images":
            listes["visuelle_texte"] = self._interroger(
                COLLECTION_IMAGES, self.encodeur_image.encoder_textes([question])[0], filtre)
            if photo is not None:
                listes["visuelle_photo"] = self._interroger(
                    COLLECTION_IMAGES, self.encodeur_image.encoder_images([photo])[0], filtre)
        return fusion_rrf(listes, k=k)

    def fermer(self) -> None:
        self.client.close()