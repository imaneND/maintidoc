"""API de recherche MaintiDoc : POST /search, GET /image et GET /page (ouvertures protégées).

Lancement : uvicorn src.api.main:app --port 8000
"""
from __future__ import annotations

import dataclasses
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response

from src.acces.controle import PageIntrouvable, lire_fichier_image, lire_page
from src.acces.utilisateurs import AccesRefuse, obtenir_utilisateur
from src.ingestion.inventaire import lire_inventaire
from src.recherche.recherche import CONFIGURATIONS, Moteur
from src.stockage.postgres import DocumentsPostgres, PassagesPostgres

EXTENSIONS_PHOTO = {".jpg", ".jpeg", ".png", ".webp"}
TAILLE_MAX_PHOTO = 10 * 1024 * 1024
TYPES_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".webp": "image/webp"}

app = FastAPI(title="MaintiDoc – recherche multimodale")


@lru_cache
def get_moteur():
    return Moteur()


@lru_cache
def get_documents():
    if os.environ.get("DROITS_SOURCE", "postgres") == "inventaire":
        return {d.document_id: d for d in lire_inventaire(os.environ.get("CORPUS_DIR", "corpus"))}
    return DocumentsPostgres()


@lru_cache
def get_passages():
    return PassagesPostgres()


def get_extraits_dir():
    return os.environ.get("EXTRAITS_DIR", "data/extraits")


@app.get("/health")
def health():
    return {"statut": "ok"}


@app.post("/search")
def search(utilisateur: str = Form(...), question: str = Form(...),
           configuration: str = Form("texte_images"), k: int = Form(5),
           photo: UploadFile | None = File(None), moteur=Depends(get_moteur)):
    if configuration not in CONFIGURATIONS:
        raise HTTPException(422, f"Configuration inconnue : {configuration!r} {CONFIGURATIONS}")
    if not 1 <= k <= 20:
        raise HTTPException(422, "k doit être compris entre 1 et 20.")
    try:
        obtenir_utilisateur(utilisateur, moteur.utilisateurs)   # refus avant même de lire la photo
    except AccesRefuse as erreur:
        raise HTTPException(403, str(erreur))

    chemin_photo = None
    try:
        if photo is not None and photo.filename:
            suffixe = Path(photo.filename).suffix.lower()
            if suffixe not in EXTENSIONS_PHOTO:
                raise HTTPException(422, f"Format de photo non accepté ({sorted(EXTENSIONS_PHOTO)}).")
            contenu = photo.file.read(TAILLE_MAX_PHOTO + 1)
            if len(contenu) > TAILLE_MAX_PHOTO:
                raise HTTPException(413, "Photo trop volumineuse (10 Mo maximum).")
            with tempfile.NamedTemporaryFile(suffix=suffixe, delete=False) as f:
                f.write(contenu)
                chemin_photo = Path(f.name)
        resultats = moteur.rechercher(utilisateur, question, chemin_photo, k, configuration)
    except AccesRefuse as erreur:
        raise HTTPException(403, str(erreur))
    except ValueError as erreur:
        raise HTTPException(422, str(erreur))
    finally:
        if chemin_photo is not None:
            chemin_photo.unlink(missing_ok=True)

    sortie = []
    for r in resultats:
        d = dataclasses.asdict(r)
        d["image_url"] = ("/image?" + urlencode({"utilisateur": utilisateur,
                                                 "document_id": r.document_id,
                                                 "fichier": r.fichier_image})
                          if r.fichier_image else None)
        sortie.append(d)
    return {"utilisateur": utilisateur, "configuration": configuration, "resultats": sortie}


@app.get("/image")
def image(utilisateur: str, document_id: str, fichier: str, moteur=Depends(get_moteur),
          documents=Depends(get_documents), extraits=Depends(get_extraits_dir)):
    try:
        u = obtenir_utilisateur(utilisateur, moteur.utilisateurs)
        donnees = lire_fichier_image(u, document_id, fichier, documents, extraits)
    except AccesRefuse as erreur:
        raise HTTPException(403, str(erreur))
    except FileNotFoundError:
        raise HTTPException(404, "Fichier introuvable.")
    return Response(content=donnees,
                    media_type=TYPES_MIME.get(Path(fichier).suffix.lower(), "application/octet-stream"))


@app.get("/page")
def ouvrir_page(utilisateur: str, document_id: str, page: int = Query(..., ge=1),
                moteur=Depends(get_moteur), documents=Depends(get_documents),
                passages=Depends(get_passages)):
    try:
        u = obtenir_utilisateur(utilisateur, moteur.utilisateurs)
        elements = lire_page(u, document_id, page, documents, passages)
    except AccesRefuse as erreur:
        raise HTTPException(403, str(erreur))
    except PageIntrouvable as erreur:
        raise HTTPException(404, str(erreur))
    sortie = []
    for e in elements:
        fichier = e.pop("fichier_image")
        e["image_url"] = ("/image?" + urlencode({"utilisateur": utilisateur, "document_id": document_id,
                                                 "fichier": fichier}) if fichier else None)
        sortie.append(e)
    return {"document_id": document_id, "page": page, "elements": sortie}