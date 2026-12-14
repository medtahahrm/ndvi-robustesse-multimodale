# Mini-projet n° 2 : robustesse des modèles d'IA face aux données satellitaires multimodales manquantes

Prédiction du NDVI à la période suivante (t+1) dans la plaine du Haouz
(Maroc, semi-aride) à partir de trois modalités : optique (Sentinel-2),
radar (Sentinel-1) et climat (CHIRPS + ERA5-Land). On étudie la dégradation
des performances quand des données manquent, puis une stratégie de
robustesse : entraînement avec absences simulées + masques de disponibilité.

## Contenu du dépôt

| Élément | Fichier |
|---|---|
| Rapport scientifique (13 sections) | `rapport/Rapport_MiniProjet2.docx` |
| Présentation PowerPoint (11 diapositives, avec notes d'orateur) | `rapport/Presentation_MiniProjet2.pptx` |
| Notebook complet et exécutable | `notebooks/miniprojet2_robustesse.ipynb` |
| Données utilisées | `data/raw/observations.csv`, `data/raw/points.csv` (+ références ci-dessous) |
| Modèle de référence | `outputs/modeles/rf_reference.joblib`, créé en exécutant le notebook (non versionné : 47 Mo) |
| Scénarios expérimentaux | `src/experiences.py` (décrits dans le rapport, section 8) |
| Tableaux comparatifs | `outputs/tables/*.csv` |
| Graphiques de robustesse | `outputs/figures/*.png` |
| Documentation des choix | ce README + `src/config.py` |

Le rapport et la présentation sont régénérés à partir des résultats avec
`python outils/construire_rapport.py` et `node outils/construire_presentation.js`.

## Accès aux données (Google Earth Engine)

| Donnée | Identifiant de la collection GEE |
|---|---|
| Sentinel-2 niveau 2A harmonisé | `COPERNICUS/S2_SR_HARMONIZED` |
| Sentinel-1 GRD | `COPERNICUS/S1_GRD` |
| Précipitations CHIRPS journalières | `UCSB-CHG/CHIRPS/DAILY` |
| ERA5-Land journalier agrégé | `ECMWF/ERA5_LAND/DAILY_AGGR` |
| Occupation du sol ESA WorldCover 2021 | `ESA/WorldCover/v200` |

Extraction réalisée le 9 décembre 2026 avec le projet GEE `miniprojet-ndvi`
(usage non commercial).

## Organisation

```
src/
  config.py                zone, période, découpage, groupes de variables
  extraction_gee.py        extraction Google Earth Engine -> data/raw/
  preparation.py           harmonisation, variables, cible, masques, découpage
  experiences.py           modèles, scénarios A–F/V, augmentation, métriques
  figures.py               graphiques
  donnees_synthetiques.py  faux jeu de données pour TESTER le code uniquement
outils/construire_notebook.py   génère le notebook
notebooks/miniprojet2_robustesse.ipynb   notebook principal (Axes 2 à 5)
data/raw/                  CSV extraits de GEE (à produire)
outputs/figures, outputs/tables   résultats (créés par le notebook)
```

## Exécution

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

1. **Extraction GEE.** Il faut un compte Earth Engine et un projet Google
   Cloud :

   ```powershell
   .venv\Scripts\earthengine authenticate
   ```

   ```powershell
   .venv\Scripts\python -m src.extraction_gee --projet VOTRE_PROJET_GCP --mode direct
   ```

   Le mode `direct` télécharge période par période dans `data/raw/` et
   reprend là où il s'est arrêté en cas de coupure. Le mode `drive` lance un
   export par année vers Google Drive ; copier ensuite les CSV dans `data/raw/`.

2. **Notebook.** Ouvrir `notebooks/miniprojet2_robustesse.ipynb` et tout
   exécuter (variable `SYNTHETIQUE = False`).

Pour tester le code sans GEE : `python -m src.donnees_synthetiques`, puis
exécuter le notebook avec la variable d'environnement `MP2_SYNTHETIQUE=1`.
Les sorties vont dans `outputs/synthetique/`. **Ces résultats sont fictifs et
ne doivent pas apparaître dans le rapport.**

## Choix méthodologiques (à reprendre dans le rapport)

| Choix | Valeur | Justification |
|---|---|---|
| Zone | Haouz, bbox [-8.4, 31.3, -7.6, 31.8] | semi-aride, cultures pluviales + irriguées + parcours |
| Période | 2019–2024 | commune à S1, S2 SR harmonisé, CHIRPS, ERA5-Land |
| Pas de temps | 12 jours | revisite S1 au Maroc depuis la panne de S1B (déc. 2021) ; 2–3 passages S2 par période |
| Points | 500, stratifiés ESA WorldCover (arbustes 120, prairies 150, cultures 230) | diversité des dynamiques de végétation |
| Harmonisation spatiale | tampon de 20 m par point ; CHIRPS/ERA5 lus au pixel englobant | les produits climatiques sont beaucoup plus grossiers (5–9 km) |
| Masque nuages S2 | classes SCL 4, 5, 6 gardées | exclut nuages, ombres, cirrus, neige |
| Radar | moyenne en linéaire puis dB ; orbites ascendante et descendante mélangées | plus d'acquisitions ; limite : effet d'angle d'incidence |
| Cible | NDVI observé à t+1 | aucune entrée ne vient de t+1 ; seules les cibles **observées** sont gardées (pas d'interpolation) |
| Découpage | train 2019–22, val 2023, test 2024 **et** blocs spatiaux de 0,05° disjoints | évite les fuites temporelles et spatiales |
| Jeu de test de référence | lignes complètes du test, identique pour tous les scénarios | comparaison cohérente |
| Imputation | moyenne d'entraînement | simple ; rend les masques utiles (valeur imputée ≠ valeur observée) |

### Trois types d'absence bien distingués

- **Variable supprimée** (V1 : EVI ; V2 : VH) : la variable n'existe pour aucune ligne.
- **Observations absentes** (B : optique, R : radar, de 80 % à 20 % de
  disponibilité) : des *images* (point, date) sont supprimées. Une image
  supprimée retire le groupe courant de la ligne t **et** la variable retardée
  de la ligne t+1. 5 tirages, moyenne ± écart-type.
- **Modalité absente** (C, D, E ; F1–F3 pour deux modalités) : toutes les
  variables du capteur manquent.

### Masques de disponibilité

Un masque par acquisition : `m_optique_t`, `m_optique_lag`, `m_radar_t`,
`m_radar_lag`, `m_climat`. C'est une version plus fine du tableau 3 colonnes
du sujet, car l'image de t et celle de t-1 peuvent manquer indépendamment.

### Stratégies comparées (Axe 5)

1. Entraîné sur données complètes (+ imputation au test)
2. Entraîné sur données augmentées par absences simulées (modalité retirée
   avec p = 0,25, image retirée avec p = 0,2, 3 copies + original)
3. Comme 2, avec les masques en entrée
4. Option : HistGradientBoosting qui gère les NaN nativement, avec masques
5. Borne haute : un modèle spécialisé réentraîné sans la modalité absente

## Points de vigilance

- L'extraction GEE n'a pas encore été lancée sur les vraies données :
  vérifier le premier CSV (valeurs NDVI entre 0 et 1, VV autour de −10 à
  −15 dB, pluie en mm).
- Si le test complet est trop petit (< 1000 lignes), passer
  `MODE_DECOUPAGE = "temporel"` dans `config.py` ou augmenter le nombre de
  points, et le signaler dans le rapport.
- Ajouter au moins 5 références scientifiques (les 5 du sujet sont un bon départ).
