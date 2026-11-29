"""Utilisateurs fictifs, groupes d'accès et filtre Qdrant (refus par défaut)."""
from __future__ import annotations

from dataclasses import dataclass

import yaml
from qdrant_client import models

CONFIG_PAR_DEFAUT = "config/utilisateurs.yaml"


class AccesRefuse(Exception):
    """Levée quand un utilisateur n'a pas le droit d'accéder à une ressource."""


@dataclass(frozen=True)
class Utilisateur:
    id: str
    groupes: tuple[str, ...]


def charger_utilisateurs(chemin=CONFIG_PAR_DEFAUT) -> dict[str, Utilisateur]:
    """Lit le fichier de configuration ; refuse un groupe qui n'est pas déclaré."""
    with open(chemin, encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}
    valides = set(config.get("groupes", []))
    utilisateurs = {}
    for u in config.get("utilisateurs", []):
        groupes = tuple(u.get("groupes", []))
        inconnus = [g for g in groupes if g not in valides]
        if inconnus:
            raise ValueError(f"{u['id']} : groupes non déclarés {inconnus}")
        utilisateurs[u["id"]] = Utilisateur(u["id"], groupes)
    return utilisateurs


def obtenir_utilisateur(utilisateur_id: str, utilisateurs: dict[str, Utilisateur]) -> Utilisateur:
    """Refus par défaut : utilisateur inconnu ou sans aucun groupe = aucun accès."""
    u = utilisateurs.get(utilisateur_id)
    if u is None or not u.groupes:
        raise AccesRefuse(f"Accès refusé : utilisateur inconnu ou sans groupe ({utilisateur_id!r})")
    return u


def filtre_acces(utilisateur: Utilisateur) -> models.Filter:
    """Filtre à passer DANS la requête Qdrant : seuls les points dont au moins un
    groupe d'accès est un groupe de l'utilisateur peuvent être renvoyés."""
    if not utilisateur.groupes:
        raise AccesRefuse(f"Accès refusé : {utilisateur.id!r} n'a aucun groupe")
    return models.Filter(must=[models.FieldCondition(
        key="groupes_acces", match=models.MatchAny(any=list(utilisateur.groupes)))])