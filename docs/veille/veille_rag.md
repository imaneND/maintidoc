# VEILLE SCIENTIFIQUE • PROJET MAINTIDOC — LIVRABLE 2

**Bonnes pratiques pour un système RAG multimodal de maintenance**

Équipe : BIKIKRE-NADIF | Date de consultation des sources : 29 novembre 2026

## 1. Méthodologie de veille

Cette veille vise à éclairer les choix techniques du livrable 2 de MaintiDoc, consacré à l’ingestion, à l’indexation, à la recherche multimodale et au contrôle d’accès. Quatre questions ont guidé la recherche :

- (1) comment segmenter des documents techniques sans perdre leur structure ?
- (2) comment retrouver des figures et des pages à partir de texte ou d’images ?
- (3) comment appliquer les permissions au moment de la recherche ?
- (4) comment mesurer la pertinence des résultats ?

**Outils utilisés.** Moteurs de recherche et bases de publications (arXiv, actes de conférence), documentations officielles de Microsoft Learn, Qdrant et Ragas, et un assistant IA, utilisé pour proposer des pistes de recherche et relire le document. Aucune source n’a été retenue sans avoir été ouverte et lue par l’équipe. **Période.** Novembre 2026 ; sources consultées le 29 novembre 2026. Les publications scientifiques constituent les sources primaires ; les documentations décrivent les mécanismes opérationnels des outils.

## 2. Fiches thématiques

### 2.1. Découpage des documents (chunking)

**Problème.** Un document technique peut mêler procédures, avertissements, tableaux, légendes et schémas. Un découpage arbitraire risque de séparer une instruction de ses conditions d’application ou de perdre le titre qui donne son sens à un passage. À l’inverse, des segments trop longs introduisent du contenu peu pertinent et augmentent le coût de l’indexation et de la recherche.

**Approches courantes.** Le découpage à taille fixe est simple et reproductible ; le chevauchement conserve une partie du contexte entre segments ; le découpage structurel suit les titres, paragraphes et éléments du document ; les approches sémantiques cherchent des frontières cohérentes avec le contenu. Microsoft recommande d’analyser la structure du document et de choisir la stratégie en fonction des documents et des requêtes plutôt que d’appliquer une taille universelle [S1]. La même page décrit le découpage à taille fixe avec chevauchement et conseille, dans ce cas, de compter en tokens plutôt qu’en caractères [S1].

**Avantages et limites.** La taille fixe facilite le paramétrage, mais peut couper une unité de sens. Le chevauchement réduit ce risque, au prix d’une redondance accrue. Le découpage structurel respecte mieux l’organisation des manuels, mais dépend de la qualité de l’extraction et de la détection des titres. Le découpage sémantique peut mieux préserver le sens, mais ajoute de la complexité et doit être évalué sur le corpus réel.

**Choix retenu pour MaintiDoc.** Conserver les tableaux comme unités autonomes et maintenir chaque figure avec sa légende, sa page et sa version. Découper le texte par page : une page courte reste un seul passage ; une page longue est coupée en passages d’environ 1 000 caractères avec 150 caractères de chevauchement. Cette taille est une hypothèse de départ, mesurée en caractères et non en tokens, et non vérifiée sur un échantillon de manuels : elle sera comparée à d’autres réglages lors de l’évaluation complète. Le découpage selon les titres et sous-titres n’est pas encore mis en œuvre.

### 2.2. Recherche multimodale et représentation des images

**Problème.** Dans MaintiDoc, une information utile peut être portée par le texte, une photographie, un voyant, un schéma ou la disposition d’un tableau. Une recherche uniquement textuelle peut manquer une information visuelle, tandis qu’une recherche uniquement visuelle peut ne pas exploiter les termes techniques formulés par le technicien.

**Approches courantes.** Les encodeurs de type CLIP apprennent à rapprocher les représentations vectorielles d’images et de textes associés, ce qui permet de comparer une requête textuelle à des images. SigLIP étudie une fonction de perte sigmoïde pour le pré-entraînement image-texte et constitue une référence scientifique sur l’alignement de ces modalités [S3]. Une autre famille indexe directement les pages comme des images : ColPali produit des représentations multi-vecteurs à partir de pages de documents et évalue cette approche sur le benchmark ViDoRe [S2]. Les résultats de recherche textuelle et visuelle peuvent ensuite être fusionnés, par exemple par Reciprocal Rank Fusion (RRF), comme le prévoit le cahier des charges du livrable.

**Avantages et limites.** Un encodeur image-texte est adapté à la recherche croisée texte-image, mais ses performances dépendent du domaine, de la langue et du modèle retenu. La recherche directe sur les pages peut préserver la mise en page et les relations visuelles, mais elle est plus exigeante en calcul et ne correspond pas nécessairement à l’architecture imposée. La fusion des classements combine des signaux complémentaires, mais ne garantit pas à elle seule la pertinence : elle doit être testée avec des requêtes annotées.

**Choix retenu pour MaintiDoc.** Respecter l’architecture du cahier des charges : utiliser un encodeur multilingue compatible CLIP pour indexer les figures, schémas et photographies, après comparaison de deux modèles dans les mêmes conditions. Le benchmark (eval/benchmark_outils.csv) oppose clip-ViT-B-32-multilingual-v1 et OpenCLIP xlm-roberta-base-ViT-B-32 : la bonne figure arrive dans les 5 premiers résultats pour 11 questions sur 18 avec OpenCLIP, contre 4 sur 18 ; OpenCLIP est retenu. SigLIP [S3] sert de référence scientifique et n’est pas le modèle utilisé. Conserver les images originales, leurs identifiants et leurs pages d’origine. Mettre en œuvre une recherche textuelle et une recherche visuelle, fusionnées par RRF. Dans notre évaluation, cette fusion classe moins bien les résultats que le texte seul (voir le tableau de synthèse). ColPali [S2] est retenu comme référence comparative de la littérature, pas comme remplacement de CLIP.

### 2.3. Métadonnées et contrôle d’accès

**Problème.** Les documents de maintenance peuvent être réservés à des groupes distincts. Si les permissions ne sont appliquées qu’après la recherche, des résultats interdits peuvent déjà avoir été récupérés ou exposés dans les journaux, les extraits ou l’interface.

**Approches courantes.** Qdrant permet de filtrer les points à partir de champs du payload pendant une requête. Sa documentation décrit les conditions logiques et recommande de créer des index de payload pour les champs utilisés fréquemment dans les filtres [S4]. Pour la séparation de groupes, Qdrant documente notamment le partitionnement logique par champ de payload, le sharding dédié et des approches hybrides de multitenancy [S5].

**Avantages et limites.** Le filtrage par payload est simple à intégrer à une collection partagée et évite de multiplier les collections. Il exige toutefois que les métadonnées soient fiables, que les filtres soient systématiquement ajoutés par le serveur et que les accès directs aux fichiers soient eux aussi contrôlés. Le sharding dédié peut renforcer l’isolation, mais augmente les coûts opérationnels et n’est pas nécessairement adapté à un petit prototype.

**Choix retenu pour MaintiDoc.** Associer à chaque élément indexé les métadonnées issues de l’inventaire, notamment l’identifiant du document, sa version, la page, le type d’élément, l’équipement et les groupes autorisés. Construire le filtre d’accès côté serveur à partir de l’identité de l’utilisateur et l’appliquer avant toute recherche textuelle ou visuelle. Protéger également les routes d’ouverture des pages et images. Les tests démontrent qu’une requête ciblant explicitement un document interdit ne permet pas de le retrouver.

### 2.4. Évaluation de la qualité de la recherche

**Problème.** Une démonstration ponctuelle ne permet pas de savoir si le système retrouve régulièrement les bons passages et les bonnes figures. Il faut distinguer la qualité du classement des résultats de la qualité d’une réponse générée. Le livrable 2 évalue d’abord la recherche ; la génération par le modèle vision-langage est prévue à l’étape suivante.

**Approches courantes.** Les mesures de recherche d’information incluent notamment Recall@K, qui mesure la présence des éléments pertinents dans les K premiers résultats, et MRR@K, qui valorise le rang du premier résultat pertinent. Les travaux RAGAS soulignent que l’évaluation doit distinguer la récupération du contexte, son exploitation par le modèle et la qualité de la réponse [S6]. La documentation Ragas présente des métriques complémentaires comme Context Precision, Context Recall et Faithfulness, destinées à différents aspects d’un système RAG [S7].

**Avantages et limites.** Recall@5 est facile à interpréter et convient à la question « un élément attendu figure-t-il parmi les cinq premiers ? ». MRR@10 tient compte de la position du premier résultat pertinent. Ces métriques nécessitent toutefois des questions et des éléments attendus correctement annotés. Les métriques évaluées par un modèle peuvent accélérer l’analyse de réponses générées, mais elles ne remplacent pas l’annotation humaine et ne sont pas nécessaires pour mesurer le seul classement du livrable 2.

**Choix retenu pour MaintiDoc.** Constituer un jeu de 20 questions annotées avec document et page attendus, dont 5 avec photographie et 3 cas contradictoires ou ambigus. Comparer, sur les mêmes questions, la recherche textuelle seule et la recherche texte-image fusionnée, relever pour chaque question si un élément attendu apparaît dans les cinq premiers résultats et analyser trois cas dans le rapport. Recall@5 et MRR@10 sont calculés par script (scripts/evaluer_recherche.py) sur les 16 questions ayant un élément attendu ; les 4 questions d’accès refusé sont évaluées séparément (aucun résultat d’un document interdit). Les métriques de génération ne sont pas présentées comme des résultats du livrable 2.

## 3. Tableau de synthèse des bonnes pratiques

| Bonne pratique | Source(s) | Décision | Justification pour MaintiDoc |
|---|---|---|---|
| Conserver les tableaux et les figures (avec légende, page et version) comme éléments autonomes | [S1] | Appliquée | Visible dans src/ingestion/extraction.py et passages.py ; chaque élément porte document, version, page et type. |
| Découper selon les titres et les sections | [S1] | Reportée (semaine 5) | Le découpage actuel suit les pages puis la taille ; la détection des titres reste à tester. |
| Indexer séparément le texte et les images avec un encodeur texte-image multilingue, deux modèles comparés | [S3], cahier des charges | Appliquée | Benchmark : OpenCLIP retrouve la bonne figure dans le top 5 pour 11 questions sur 18, contre 4 sur 18 (eval/benchmark_outils.csv). |
| Indexer directement les pages comme des images (ColPali) | [S2] | Écartée | Hors de l’architecture imposée par le cahier des charges ; sert de référence comparative. |
| Fusionner les classements textuel et visuel avec RRF | cahier des charges | Appliquée, limites constatées | Notre évaluation (première exécution) : Recall@5 de 0,88 contre 0,94 et MRR@10 de 0,44 contre 0,76 pour le texte seul. |
| Filtrer les groupes autorisés avant la recherche et protéger l’ouverture des pages et des images | [S4], [S5] | Appliquée | Filtre sur la charge utile appliqué dans la requête ; tests automatiques (pytest). |
| Évaluer les mêmes questions sur les deux configurations (Recall@K, MRR@K) et analyser les échecs | [S6], [S7] | Appliquée | scripts/evaluer_recherche.py ; 20 questions annotées, trois cas analysés dans le rapport. |

## 4. Références bibliographiques

- **[S1]** Microsoft. *Develop a RAG Solution on Azure — RAG chunking phase*. Azure Architecture Center, documentation en ligne, page mise à jour le 18 juin 2026, consultée le 29 novembre 2026. Présente les stratégies de découpage et l’importance de la structure documentaire. <https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/rag/rag-chunking-phase>

- **[S2]** Faysse, M., Sibille, H., Wu, T., Omrani, B., Viaud, G., Hudelot, C. & Colombo, P. (2024). *ColPali: Efficient Document Retrieval with Vision Language Models*. arXiv:2407.01449. Publication scientifique primaire. Présente une approche de recherche de documents à partir de représentations visuelles des pages. <https://arxiv.org/abs/2407.01449>

- **[S3]** Zhai, X., Mustafa, B., Kolesnikov, A. & Beyer, L. (2023). *Sigmoid Loss for Language Image Pre-Training*. Proceedings of the IEEE/CVF International Conference on Computer Vision (ICCV), pp. 11975–11986 (version arXiv : 2303.15343). Publication scientifique primaire. Étudie l’apprentissage conjoint des représentations image-texte. <https://arxiv.org/abs/2303.15343>

- **[S4]** Qdrant. *Filtering*. Documentation officielle en ligne, consultée le 29 novembre 2026 (date de mise à jour non affichée). Décrit les filtres de recherche fondés sur les métadonnées (payload) et les index associés. <https://qdrant.tech/documentation/search/filtering/>

- **[S5]** Qdrant. *Configure Multitenancy*. Documentation officielle en ligne, consultée le 29 novembre 2026 (date de mise à jour non affichée). Présente le partitionnement par payload, le sharding et les compromis d’isolation entre tenants. <https://qdrant.tech/documentation/manage-data/multitenancy/>

- **[S6]** Es, S., James, J., Espinosa-Anke, L. & Schockaert, S. (2023, version révisée en 2025). *Ragas: Automated Evaluation of Retrieval Augmented Generation*. arXiv:2309.15217. Publication scientifique primaire. Propose un cadre d’évaluation distinguant récupération du contexte, exploitation et génération. <https://arxiv.org/abs/2309.15217>

- **[S7]** Ragas. *List of Available Metrics*. Documentation officielle en ligne, consultée le 29 novembre 2026 (date de mise à jour non affichée). Référence complémentaire pour les métriques de précision du contexte, rappel du contexte et fidélité ; à utiliser pour les étapes comportant une génération. <https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/>

### Vérification des sources et périmètre

Les sept sources ont été ouvertes, lues et vérifiées par l’ensemble des membres de l’équipe avant la remise, et leurs liens fonctionnent. Les sources [S2], [S3] et [S6] sont des publications scientifiques primaires publiées à partir de 2023 ; elles satisfont l’exigence minimale de deux sources primaires. La page [S1] affiche une mise à jour au 18 juin 2026 ; les pages [S4], [S5] et [S7] n’affichent pas de date de mise à jour. La liste est reprise dans sources_veille.csv.

Cette veille porte sur l’ingestion, l’indexation, la recherche multimodale, le contrôle d’accès et la première évaluation de la recherche. La génération des réponses par le VLM, le reranking et les actions MCP relèvent des étapes ultérieures du projet MaintiDoc.


