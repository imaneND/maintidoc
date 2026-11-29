"""Encodeurs : texte (BGE-M3) et texte-image (CLIP multilingue, deux candidats)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
from PIL import Image

DEVICE = "cpu"
NOM_BGE = "BAAI/bge-m3"
LONGUEUR_MAX_BGE = 512      # tokens ; nos passages (<= 1500 caractères) tiennent largement
TAILLE_LOT = 16


def _normaliser(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    return v / np.clip(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12, None)


def _lots(elements, taille=TAILLE_LOT):
    elements = list(elements)
    for i in range(0, len(elements), taille):
        yield elements[i:i + taille]


def _ouvrir(chemin) -> Image.Image:
    with Image.open(chemin) as im:
        return im.convert("RGB").copy()


class EncodeurTexte:
    """Embeddings denses BGE-M3 (vecteur du token [CLS], normalisé)."""
    nom = NOM_BGE

    def __init__(self, device: str = DEVICE):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self._torch, self._device = torch, device
        self._tokenizer = AutoTokenizer.from_pretrained(NOM_BGE)
        self._modele = AutoModel.from_pretrained(NOM_BGE).to(device).eval()
        self.dimension = int(self.encoder(["test"]).shape[1])

    def encoder(self, textes) -> np.ndarray:
        sorties = []
        with self._torch.inference_mode():
            for lot in _lots(textes):
                entree = self._tokenizer(lot, padding=True, truncation=True,
                                         max_length=LONGUEUR_MAX_BGE,
                                         return_tensors="pt").to(self._device)
                sortie = self._modele(**entree).last_hidden_state[:, 0]
                sorties.append(sortie.float().cpu().numpy())
        return _normaliser(np.vstack(sorties))


class EncodeurImageTexte(ABC):
    """Interface commune des encodeurs texte-image comparés au benchmark."""
    nom: str
    dimension: int

    @abstractmethod
    def encoder_textes(self, textes) -> np.ndarray: ...

    @abstractmethod
    def encoder_images(self, chemins) -> np.ndarray: ...


class ClipMultilingueST(EncodeurImageTexte):
    """Option A : texte multilingue aligné sur CLIP ViT-B/32 (images : clip-ViT-B-32)."""
    nom = "clip-ViT-B-32-multilingual-v1"

    def __init__(self, device: str = DEVICE):
        from sentence_transformers import SentenceTransformer
        self._texte = SentenceTransformer(
            "sentence-transformers/clip-ViT-B-32-multilingual-v1", device=device)
        self._image = SentenceTransformer("clip-ViT-B-32", device=device)
        self.dimension = int(self.encoder_textes(["test"]).shape[1])

    def encoder_textes(self, textes) -> np.ndarray:
        return _normaliser(self._texte.encode(list(textes), show_progress_bar=False))

    def encoder_images(self, chemins) -> np.ndarray:
        sorties = []
        for lot in _lots(chemins):
            images = [_ouvrir(c) for c in lot]
            sorties.append(self._image.encode(images, show_progress_bar=False))
        return _normaliser(np.vstack(sorties))


class OpenClipXlmR(EncodeurImageTexte):
    """Option B : OpenCLIP xlm-roberta-base-ViT-B-32 (LAION-5B)."""
    nom = "xlm-roberta-base-ViT-B-32 (laion5b_s13b_b90k)"

    def __init__(self, device: str = DEVICE):
        import open_clip
        import torch
        self._torch, self._device = torch, device
        self._modele, _, self._pretraitement = open_clip.create_model_and_transforms(
            "xlm-roberta-base-ViT-B-32", pretrained="laion5b_s13b_b90k")
        self._modele = self._modele.to(device).eval()
        self._tokenizer = open_clip.get_tokenizer("xlm-roberta-base-ViT-B-32")
        self.dimension = int(self.encoder_textes(["test"]).shape[1])

    def encoder_textes(self, textes) -> np.ndarray:
        sorties = []
        with self._torch.inference_mode():
            for lot in _lots(textes):
                tokens = self._tokenizer(lot).to(self._device)
                sorties.append(self._modele.encode_text(tokens).float().cpu().numpy())
        return _normaliser(np.vstack(sorties))

    def encoder_images(self, chemins) -> np.ndarray:
        sorties = []
        with self._torch.inference_mode():
            for lot in _lots(chemins):
                x = self._torch.stack([self._pretraitement(_ouvrir(c)) for c in lot])
                sorties.append(self._modele.encode_image(x.to(self._device)).float().cpu().numpy())
        return _normaliser(np.vstack(sorties))


ENCODEURS_IMAGE = {"clip_st": ClipMultilingueST, "openclip": OpenClipXlmR}


def creer_encodeur_image(cle: str) -> EncodeurImageTexte:
    return ENCODEURS_IMAGE[cle]()