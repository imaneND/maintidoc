"""Contrôle d'accès à l'ouverture d'un document, d'une page ou d'une image."""
from __future__ import annotations

from pathlib import Path

from src.acces.utilisateurs import AccesRefuse, Utilisateur
from src.ingestion.inventaire import Document


def verifier_acces_document(utilisateur: Utilisateur, document_id: str,
                            documents: dict[str, Document]) -> Document:
    """Même message si le document n'existe pas ou s'il est interdit : on ne révèle rien."""
    doc = documents.get(document_id)
    if doc is None or not set(utilisateur.groupes) & set(doc.groupes_acces):
        raise AccesRefuse(f"Accès refusé au document {document_id!r} pour {utilisateur.id!r}")
    return doc


def lire_fichier_image(utilisateur: Utilisateur, document_id: str, chemin,
                       documents: dict[str, Document],
                       dossier_extraits="data/extraits") -> bytes:
    """Ouvre une image (figure, page scannée, photo) si l'utilisateur a accès au document
    ET si le fichier appartient bien à ce document."""
    doc = verifier_acces_document(utilisateur, document_id, documents)
    chemin = Path(chemin).resolve()
    dossier_doc = (Path(dossier_extraits) / document_id).resolve()
    if chemin != doc.chemin.resolve() and dossier_doc not in chemin.parents:
        raise AccesRefuse(f"Accès refusé : ce fichier n'appartient pas à {document_id!r}")
    return chemin.read_bytes()

class PageIntrouvable(LookupError):
    """La page n'existe pas (levée seulement après le contrôle d'accès)."""


def lire_page(utilisateur: Utilisateur, document_id: str, page: int, documents, passages) -> list[dict]:
    """Texte d'une page. Le droit est vérifié AVANT toute lecture ; un document interdit
    et un document inexistant donnent le même refus, même pour une page qui n'existe pas."""
    verifier_acces_document(utilisateur, document_id, documents)
    elements = passages.texte_page(document_id, page)
    if not elements:
        raise PageIntrouvable(f"Page {page} introuvable dans {document_id!r}")
    return elements