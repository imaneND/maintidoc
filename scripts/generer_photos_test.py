"""Génère les photos de requête de l'évaluation : versions dégradées des photos du corpus."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

CORPUS_IMAGES = Path("corpus/images")
SORTIE = Path("eval/photos")

# (fichier de sortie, photo source, angle en degrés, marge rognée, luminosité, flou, bruit)
VARIANTES = [
    ("q12.jpg", "photo_panneau_pompe_a.jpg", 6, 0.08, 0.85, 1.0, 8),
    ("q13.jpg", "photo_panneau_pompe_b.jpg", -7, 0.10, 1.15, 1.2, 8),
    ("q14.jpg", "photo_panneau_ge_c.jpg", 5, 0.06, 0.90, 1.0, 10),
    ("q15.jpg", "photo_panneau_ge_d.jpg", -5, 0.12, 1.10, 1.4, 10),
    ("q16.jpg", "photo_panneau_pompe_a.jpg", -10, 0.15, 1.20, 1.6, 12),
]


def degrader(image, angle, marge, luminosite, flou, bruit, rng):
    image = image.convert("RGB")
    image = image.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=(235, 235, 235))
    largeur, hauteur = image.size
    mx, my = int(largeur * marge), int(hauteur * marge)
    image = image.crop((mx, my, largeur - mx, hauteur - my))
    image = ImageEnhance.Brightness(image).enhance(luminosite)
    image = image.filter(ImageFilter.GaussianBlur(flou))
    tableau = np.asarray(image, dtype=np.float32)
    tableau = tableau + rng.normal(0, bruit, tableau.shape)
    return Image.fromarray(np.clip(tableau, 0, 255).astype(np.uint8))


def main() -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    for sortie, source, angle, marge, luminosite, flou, bruit in VARIANTES:
        chemin = CORPUS_IMAGES / source
        if not chemin.is_file():
            print(f"MANQUANT : {chemin}")
            continue
        with Image.open(chemin) as image:
            resultat = degrader(image, angle, marge, luminosite, flou, bruit, rng)
        resultat.save(SORTIE / sortie, quality=85)
        print(f"{SORTIE / sortie}  <-  {source}")


if __name__ == "__main__":
    main()