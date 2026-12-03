
# MaintiDoc — Assistant documentaire multimodal et agentique pour la maintenance

## 1. Présentation du projet

MaintiDoc est un assistant documentaire multimodal et agentique destiné aux techniciens et responsables de maintenance.

Il permet de poser des questions sur des équipements industriels à partir de documents techniques et de photographies.

L'assistant recherche les informations pertinentes dans le corpus documentaire et fournit des réponses accompagnées de références précises : document, page et figure.

Il peut également consulter l'historique des interventions via un outil MCP et préparer des tickets de maintenance. La création d'un ticket nécessite obligatoirement une validation humaine.

## 2. Objectifs du projet

- Faciliter la recherche d'informations dans les documents techniques.
- Comprendre les questions accompagnées de photographies.
- Retrouver les informations pertinentes dans les manuels et procédures.
- Fournir des réponses justifiées par des sources vérifiables.
- Consulter les historiques de maintenance.
- Préparer des tickets de maintenance avec approbation humaine.
- Garantir le contrôle des accès aux documents.

## 3. Familles d'équipements étudiées

Le corpus documentaire couvre deux familles :

- **Famille 1 :** Pompes centrifuges.
- **Famille 2 :** Groupes électrogènes diesel.

## 4. Structure du dépôt

```text
maintidoc/
│
├── README.md
├── .gitignore
│
├── docs/
│   └── diagrammes/
│
└── corpus/
    ├── inventaire.csv
    ├── prompts_corpus.md
    │
    ├── documents/
    │   ├── famille_1/
    │   └── famille_2/
    │
    └── images/
```

## 5. Corpus documentaire

Le corpus est constitué de 30 à 50 documents portant sur les deux familles d'équipements étudiées.

Il comprend :
- Des manuels techniques.
- Des procédures de maintenance.
- Des fiches de sécurité.
- Des schémas techniques.
- Des tableaux de codes d'alarme.
- Des photographies de panneaux et de voyants.
- Des historiques d'interventions fictifs.

Le fichier `inventaire.csv` contient les métadonnées de chaque document : identifiant, titre, famille d'équipement, format, provenance, licence, vérification et groupe d'accès.

Le fichier `prompts_corpus.md` assure la traçabilité des prompts utilisés pour rechercher ou générer les documents.

Les documents sont vérifiés et corrigés par les membres de l'équipe avant leur intégration au corpus.

## 6. Architecture cible

L'architecture envisagée repose sur plusieurs blocs fonctionnels :

- Interface utilisateur.
- API et authentification.
- Orchestration des requêtes.
- Ingestion documentaire et OCR.
- Recherche documentaire multimodale (RAG).
- Modèle vision-langage (VLM).
- Client et serveur MCP.
- Vérification des citations.
- Validation humaine.
- Stockage documentaire et index.

## 7. Sécurité et contrôle d'accès

Le projet prévoit :

- Une authentification des utilisateurs.
- Une séparation des accès selon les familles d'équipements.
- Une vérification des autorisations avant la recherche documentaire.
- Une protection contre les injections de prompt.
- Une vérification des sources avant la génération de la réponse.
- Une validation humaine obligatoire avant la création d'un ticket.

Les données utilisées dans le projet sont fictives ou publiques et vérifiées. Aucune donnée personnelle réelle n'est intégrée au corpus.

## 8. Organisation de l'équipe

**Membres de l'équipe :**
- Bikikre Rania
- Imane Nadif

**Module :** IA générative multimodale  
**Établissement :** EMSI  
**Année universitaire :** 2026–2027

## 9. État du projet

Le livrable 1 porte sur le cadrage, la constitution du corpus documentaire, la définition de l'architecture cible, les flux de données, l'analyse des risques et l'organisation de l'équipe.

## 10. Livrable 2 : RAG multimodal (ingestion, recherche, contrôle d'accès)

### 10.1 Ce que fait le système

Le système découpe et indexe les 40 documents (texte et images), puis retrouve les passages et les figures pertinents pour une question, avec ou sans photo, **uniquement parmi les documents que l'utilisateur a le droit de consulter**. La génération de la réponse n'est pas dans ce livrable.

### 10.2 Prérequis

- Windows et PowerShell (environnement de l'équipe), Python **3.11**, Git.
- Docker Desktop (PostgreSQL, et Qdrant en mode serveur).
- **Tesseract OCR 5.4** et son modèle français, installés **hors `pip`** (voir 10.3).
- Plusieurs Go d'espace disque : d'après leurs fiches Hugging Face, BGE-M3 fait environ 2,3 Go et OpenCLIP environ 1,5 Go.

### 10.3 Installation

```powershell
git clone https://github.com/imaneND/maintidoc.git
cd maintidoc
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Si PowerShell refuse d'activer l'environnement : `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.

**Tesseract et le modèle français :**

```powershell
winget install UB-Mannheim.TesseractOCR
mkdir data\tessdata
Invoke-WebRequest -Uri https://github.com/tesseract-ocr/tessdata_fast/raw/main/fra.traineddata -OutFile data\tessdata\fra.traineddata
```

Par défaut, le code cherche `C:\Program Files\Tesseract-OCR\tesseract.exe` et `data/tessdata`. Pour changer ces chemins, définir `TESSERACT_CMD` et `TESSDATA_DIR` dans la session PowerShell.

**Configuration :**

```powershell
Copy-Item .env.example .env
```

Renseigner `POSTGRES_PASSWORD` dans `.env`, puis enregistrer. Ce fichier n'est jamais versionné ; `.env.example` ne contient aucun secret. Si le port 5432 est déjà utilisé sur la machine, modifier le port publié dans `docker-compose.yml` et `POSTGRES_PORT` dans `.env`.

### 10.4 Mise en route : ingestion, base, index, recherche

À exécuter dans cet ordre, à la racine du dépôt, avec l'environnement virtuel activé.

```powershell
# 1. PostgreSQL (et Qdrant, si le mode serveur est utilisé)
docker compose up -d

# 2. Ingestion : extraction, OCR, découpage, métadonnées -> data/passages.jsonl
python scripts/ingest.py --corpus corpus

# 3. Chargement des documents et des passages dans PostgreSQL
python scripts/charger_postgres.py

# 4. Indexation dans Qdrant (BGE-M3 pour le texte, OpenCLIP pour les images)
python scripts/indexer.py

# 5. Recherche en ligne de commande
python scripts/rechercher.py --utilisateur tech_pompes_01 "Quel est le couple de serrage pour la vidange de la pompe A ?"
python scripts/rechercher.py --utilisateur tech_pompes_01 "Que signifie ce voyant ?" --photo eval/photos/q12.jpg
```

- **Deux modes pour Qdrant.** Par défaut, l'index est un dossier local (`data/qdrant`). Pour utiliser le serveur du `docker-compose.yml`, définir `QDRANT_URL` **dans la session PowerShell** avant chaque commande d'indexation, de recherche, d'évaluation ou de lancement de l'API : `$env:QDRANT_URL = "http://localhost:6333"`. Cette variable n'est pas lue depuis `.env`. L'indexation et la recherche doivent utiliser le même mode, sinon la recherche ne trouve aucun index.
- L'ingestion peut être limitée à quelques documents : `python scripts/ingest.py --corpus corpus manuel_pompe_a proc_vidange_a_v1`. Cette commande **réécrit entièrement** `data/passages.jsonl`.
- `scripts/indexer.py` recrée les collections à chaque exécution.
- PostgreSQL n'est nécessaire ni à l'indexation, ni à la recherche en ligne de commande, ni à l'évaluation. Il l'est pour `GET /image`, `GET /page` et les tests marqués plus bas.

### 10.5 API, interface, tests, évaluation

```powershell
# API (terminal 1) puis page de test (terminal 2)
uvicorn src.api.main:app --port 8000
streamlit run src/interface/app.py

# Tests
pytest tests/ -q

# Évaluation (fermer l'API et Streamlit avant, par précaution)
python scripts/evaluer_recherche.py

# Benchmark des encodeurs texte-image
python -m scripts.benchmark_clip

# Régénérer les photos de requête de l'évaluation
python scripts/generer_photos_test.py
```

**Points d'entrée de l'API :**

| Route | Rôle |
|---|---|
| `POST /search` | Question (champs `utilisateur`, `question`, `configuration`, `k`) et photo facultative ; renvoie les `k` meilleurs résultats |
| `GET /image` | Ouverture d'une image (figure, page scannée, photo), après contrôle d'accès |
| `GET /page` | Texte d'une page, après contrôle d'accès |
| `GET /health` | État du service |

La page Streamlit appelle l'API (variable `API_URL`, `http://localhost:8000` par défaut).

### 10.6 Modèles, outils et versions

| Rôle | Outil | Détail |
|---|---|---|
| Extraction des PDF | PyMuPDF | Texte, tableaux, images intégrées ; figures vectorielles retrouvées par leur légende |
| OCR | Tesseract 5.4.0, langue `fra` | Retenu au benchmark contre EasyOCR (`eval/benchmark_outils.csv`) |
| Index texte | `BAAI/bge-m3`, licence MIT | 1024 dimensions (vecteur du jeton `[CLS]`, normalisé) |
| Index images | OpenCLIP `xlm-roberta-base-ViT-B-32`, préentraînement `laion5b_s13b_b90k`, licence MIT | 512 dimensions ; retenu au benchmark contre `clip-ViT-B-32-multilingual-v1` |
|  Base vectorielle | Qdrant 1.20.2 (serveur : image `qdrant/qdrant:v1.20.2`) ; `qdrant-client` 1.20.0 | Deux collections, `maintidoc_texte` et `maintidoc_images`, similarité cosinus |
| Métadonnées | PostgreSQL 17 (Docker) | Tables `documents` et `passages` |
| API et interface | FastAPI, Streamlit | Voir 10.5 |

Les versions exactes de toutes les bibliothèques Python sont figées dans `requirements.txt` (par exemple `torch` 2.15.0, `sentence-transformers` 6.3.0, `open_clip_torch` 4.2.2, `pymupdf` 2.2, `psycopg` 3.3.9).

### 10.7 Choix techniques

- **Découpage** : une page de moins de 1 500 caractères reste un seul passage ; une page plus longue est coupée en passages d'environ 1 000 caractères, avec 150 caractères de chevauchement. Les tableaux, les figures et les images restent des passages entiers. Ces tailles sont une hypothèse de départ, non optimisée. BGE-M3 accepte des séquences bien plus longues : la taille n'est pas imposée par le modèle.
- **Figures** : deux cas. Dans les documents du projet, les figures sont des images intégrées, rattachées à leur légende. Dans les manuels DOE, ce sont des dessins vectoriels, retrouvés par leur légende « Figure N » puis découpés en images.
- **Recherche** : une recherche textuelle (BGE-M3) et une recherche visuelle (OpenCLIP, sur le texte de la question puis, si fournie, sur la photo), fusionnées par Reciprocal Rank Fusion (k = 60, 20 candidats par liste). Le top 5 est renvoyé avec le document, la version, la page, le type d'élément, un extrait ou une miniature, et le score.
- **Deux configurations** pour l'évaluation : `texte` (index texte seul) et `texte_images` (textes et images fusionnés).
- **Métadonnées** : chaque passage porte `document_id`, `version`, `page`, `type_element`, `famille`, `equipement_ids` et `groupes_acces`, repris de `corpus/inventaire.csv`.

### 10.8 Contrôle d'accès

Utilisateurs fictifs de `config/utilisateurs.yaml` :

| Utilisateur | Groupe | Documents accessibles |
|---|---|---|
| `tech_pompes_01` | `techniciens_pompes` | 19 |
| `tech_groupes_01` | `techniciens_groupes` | 22 |
| `resp_01` | `responsables` | 40 |

- **Refus par défaut** : un utilisateur inconnu ou sans groupe n'a aucun accès.
- Le filtre par groupe est construit **avant** la recherche et passé dans la requête Qdrant elle-même (charge utile `groupes_acces`).
- L'ouverture d'une image ou d'une page vérifie les groupes du document **dans PostgreSQL** avant toute lecture. Un document interdit et un document inexistant donnent le même refus. `DROITS_SOURCE=inventaire` permet de lire l'inventaire à la place, sans Docker.
- « Ouvrir une page » renvoie le **texte extrait** et les images de la page, pas le PDF original.

### 10.9 Écart avec le cahier des charges : stockage des fichiers (MinIO)

Le cahier des charges impose PostgreSQL et MinIO pour les métadonnées et les fichiers. **PostgreSQL est en place** (10.6). **MinIO n'est pas utilisé**, pour la raison suivante : en préparant son ajout, nous avons constaté que le dépôt officiel `minio/minio` est **archivé depuis le 25 avril 2026** et que l'édition communautaire n'est plus distribuée qu'en code source (README du dépôt). Des fiches d'images tierces (Docker Hub, Unraid) indiquent aussi qu'aucune image Docker officielle n'est plus publiée depuis octobre 2025 et que les anciennes images ne reçoivent plus de mises à jour de sécurité ; **nous n'avons pas pu le confirmer auprès de MinIO**. Des images non officielles existent, nous ne les avons pas évaluées.

**Alternatives trouvées :**

| Option | Détail | Statut |
|---|---|---|
| SeaweedFS | API S3, licence Apache 2.0 d'après son README, image officielle `chrislusf/seaweedfs` (`server -s3`) | Retenue pour le livrable 3 ; benchmark chiffré à réaliser |
| Disque local | Solution actuelle : originaux dans `corpus/`, images extraites dans `data/extraits/` | En place pour le livrable 2, provisoire ; sans API S3 |

**Décision pour ce livrable :** les fichiers restent sur le disque local, ce qui suffit à l'ingestion, à la recherche et à l'ouverture des pages ; MinIO n'est pas déployé. **Le livrable 3 utilisera SeaweedFS.**

**Benchmark de stockage :** il n'a pas été réalisé dans ce livrable. Il comparera MinIO (outil imposé), SeaweedFS et le disque local sur les mêmes fichiers et la même machine, selon la qualité (contrôles fonctionnels et intégrité SHA-256), le temps d'envoi et de relecture, la mémoire et la licence, et sera consigné dans `eval/benchmark_outils.csv` au livrable 3. Les trois lignes « Stockage des fichiers » de ce fichier donnent pour l'instant la comparaison qualitative ; les temps et la mémoire y sont marqués « à mesurer ».

### 10.10 Temps mesurés (CPU)

| Étape | Durée |
|---|---|
| Ingestion des 40 documents (1 860 passages) | 397 s à la première exécution, 539 s à la dernière |
| Indexation du texte (1 856 points), mode local | 4 683 s |
| Indexation des images (329 images), mode local | 83 s |
| **Indexation complète, mode local** | **4 766 s** (environ 80 minutes) |
| Test sur 3 documents (44 passages, 6 images) | 122 s en mode local, 274 s avec le serveur Qdrant (charge de la machine variable) |
| Évaluation de 20 questions | environ 50 s par configuration, chargement des modèles non compris |

Machine : Intel Core i7-6650U à 2,20 GHz (2 cœurs, 4 threads), 16 Go de mémoire vive, disque de 512 Go, sans GPU (tous les calculs sur CPU). L'indexation complète n'a été mesurée qu'en mode local ; en mode serveur, elle n'a été testée que sur 3 documents.

### 10.11 Évaluation

Le jeu de 20 questions est dans `eval/questions_test.csv` (8 normales, 2 contradictoires, 1 ambiguë, 5 avec photo, 4 d'accès refusé). Les photos de requête sont des versions dégradées (rotation, rognage, luminosité, flou, bruit) des photos du corpus.

- **Première exécution** : texte seul, Recall@5 de 0,94 (15 questions sur 16) et MRR@10 de 0,76 ; textes et images fusionnés, Recall@5 de 0,88 (14 sur 16) et MRR@10 de 0,44. Aucune fuite d'accès sur les 4 questions d'accès.
- **Après correction de l'annotation de Q11** (les pages 6 de `manuel_ge_c` et `manuel_ge_d`, qui contiennent la ligne « TEMP | orange », ont été ajoutées aux éléments attendus) : texte seul 16 questions sur 16 dans le top 5, textes et images 15 sur 16 (échec : Q04). Les MRR de cette exécution sont dans `eval/metriques_evaluation.csv`.
- La première exécution est conservée dans `eval/resultats_evaluation_run1.csv` et `eval/metriques_evaluation_run1.csv`.
- Le Recall@5 et le MRR@10 sont calculés sur les 16 questions qui ont un élément attendu ; les 4 questions d'accès sont évaluées séparément (aucun résultat d'un document interdit).
- Les résultats des deux benchmarks d'outils (OCR et encodeur texte-image) sont dans `eval/benchmark_outils.csv`. Relancer `scripts/benchmark_clip.py` remet la colonne `decision` des lignes d'encodeurs à « À décider » : la rééditer ensuite.

### 10.12 Tests

`pytest tests/ -q` : 34 tests. Les tests du contrôle d'accès (`test_acces.py`, `test_recherche_acces.py`, `test_api.py`, `test_page.py`) n'ont besoin ni de Docker ni des modèles. Les 6 tests de `test_acces_postgres.py` lisent la vraie base : ils sont ignorés (`skipped`) si PostgreSQL n'est pas démarré ou si la table `documents` est vide, soit 28 tests exécutés sans Docker.

### 10.13 Limites connues

- 16 questions évaluables, une seule exécution, sur CPU : les résultats sont indicatifs.
- Les photos de test sont des versions dégradées d'images synthétiques : la recherche par photo n'est pas démontrée utile par ce jeu, le texte seul réussissant déjà sur ces questions.
- Dans notre évaluation, la fusion avec les images dégrade le classement par rapport au texte seul (une figure ou une page scannée reçoit deux votes dans la fusion, un par index).
- Le filtre appliqué avant la recherche s'appuie sur la charge utile de Qdrant : si les droits changent dans PostgreSQL, il faut réindexer.
- L'API identifie l'utilisateur par un simple champ, sans mot de passe (utilisateurs fictifs).
- Les fichiers sont sur le disque local, de façon provisoire : MinIO n'est pas en place et SeaweedFS est prévu au livrable 3 (10.9).
- Le benchmark OCR a été réalisé dans un notebook et n'est pas rejouable depuis ce dépôt.
- Un document peut être retrouvé à la place d'un autre très proche (exemple : couple de serrage d'une pompe A et d'une pompe B), car le nom du modèle n'est pas dans le texte encodé du passage.