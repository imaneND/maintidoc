"""Page de test Streamlit : appelle l'API de recherche (POST /search).

Lancement (API déjà démarrée) : streamlit run src/interface/app.py
"""
import os
from pathlib import Path

import httpx
import streamlit as st
import yaml

API_URL = os.environ.get("API_URL", "http://localhost:8000")
CONFIG = Path("config/utilisateurs.yaml")
DELAI = 300     # secondes : le premier appel charge les modèles

st.set_page_config(page_title="MaintiDoc – recherche", layout="wide")
st.title("MaintiDoc – recherche multimodale")

utilisateurs = [u["id"] for u in yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["utilisateurs"]]
utilisateurs.append("inconnu")      # pour montrer le refus d'accès

with st.sidebar:
    utilisateur = st.selectbox("Utilisateur", utilisateurs)
    configuration = st.radio("Configuration", ["texte_images", "texte"])
    k = st.slider("Nombre de résultats", 1, 10, 5)
    st.caption(f"API : {API_URL}")

question = st.text_input("Question")
photo = st.file_uploader("Photo (facultative)", type=["jpg", "jpeg", "png", "webp"])

if st.button("Rechercher", type="primary"):
    if not question.strip():
        st.warning("Écris une question.")
        st.stop()
    fichiers = {"photo": (photo.name, photo.getvalue(), photo.type)} if photo else None
    try:
        with st.spinner("Recherche en cours (le premier appel charge les modèles)…"):
            reponse = httpx.post(f"{API_URL}/search", timeout=DELAI, files=fichiers,
                                 data={"utilisateur": utilisateur, "question": question,
                                       "configuration": configuration, "k": k})
    except httpx.HTTPError as erreur:
        st.error(f"API injoignable : {erreur}")
        st.stop()

    if reponse.status_code == 403:
        st.error(reponse.json()["detail"])
        st.stop()
    if reponse.status_code != 200:
        st.error(f"Erreur {reponse.status_code} : {reponse.text}")
        st.stop()

    resultats = reponse.json()["resultats"]
    st.subheader(f"{len(resultats)} résultats pour {utilisateur} ({configuration})")
    for i, r in enumerate(resultats, start=1):
        colonne_image, colonne_texte = st.columns([1, 3])
        with colonne_image:
            if r["image_url"]:
                image = httpx.get(API_URL + r["image_url"], timeout=60)
                if image.status_code == 200:
                    st.image(image.content, use_container_width=True)
                else:
                    st.caption(f"Image refusée ({image.status_code})")
        with colonne_texte:
            st.markdown(f"**{i}. {r['document_id']}** ({r['version']}) — page {r['page']} — "
                        f"{r['type_element']} — score RRF {r['score']:.4f}")
            st.write(r["extrait"])
            st.caption(" | ".join(f"{nom} : rang {rang}, similarité {sim}"
                                  for nom, (rang, sim) in r["listes"].items()))
        st.divider()