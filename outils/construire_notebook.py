"""Génère notebooks/miniprojet2_robustesse.ipynb (source unique du notebook).

    python outils/construire_notebook.py
"""

from pathlib import Path

import nbformat as nbf

CELLULES = []


def md(texte):
    CELLULES.append(nbf.v4.new_markdown_cell(texte.strip()))


def code(texte):
    CELLULES.append(nbf.v4.new_code_cell(texte.strip()))


# ==========================================================================
md("""
# Mini-projet de recherche n° 2
## Robustesse des modèles d'IA face aux données satellitaires multimodales manquantes

**Tâche :** prédire le NDVI de la période suivante (t+1) à partir des
observations disponibles à la période t :

| Modalité | Source | Variables |
|---|---|---|
| Optique | Sentinel-2 SR (masque nuages SCL) | NDVI, EVI, NDVI(t-1) |
| Radar | Sentinel-1 GRD IW | VV, VH, VH−VV, VV(t-1), VH(t-1) |
| Climat | CHIRPS + ERA5-Land | pluie, cumuls 36 j et 72 j, température |
| Contexte | calendrier | sin/cos du jour de l'année (toujours disponible) |

**Zone :** plaine du Haouz (Marrakech), semi-aride. **Période :** 2019–2024,
pas de temps de 12 jours.

Plan du notebook :
1. Configuration
2. Axe 2 : construction et description du jeu de données
3. Axe 3 : modèles de référence (données complètes)
4. Axe 4 : scénarios de données manquantes
5. Axe 5 : stratégies de robustesse (augmentation, masques de disponibilité)
6. Synthèse et export des résultats
""")

md("## 1. Configuration")
code("""
import os, sys, warnings
from pathlib import Path

RACINE = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(RACINE))
warnings.filterwarnings("ignore", category=UserWarning)

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display

from src import config as C
from src import preparation as P
from src import experiences as X
from src import figures as F

pd.set_option("display.precision", 4)
pd.set_option("display.width", 140)

# --------------------------------------------------------------------------
# SOURCE DES DONNÉES
#   False -> vraies données extraites de GEE (data/raw/)   <- pour le rapport
#   True  -> données SYNTHÉTIQUES, uniquement pour tester le code
# --------------------------------------------------------------------------
SYNTHETIQUE = os.environ.get("MP2_SYNTHETIQUE", "0") == "1"

if SYNTHETIQUE:
    DOSSIER_DONNEES = C.RACINE / "data" / "synthetique"
    SORTIES = C.RACINE / "outputs" / "synthetique"
    print("⚠️  DONNÉES SYNTHÉTIQUES : résultats sans valeur scientifique, "
          "à ne PAS utiliser dans le rapport.")
else:
    DOSSIER_DONNEES = C.DOSSIER_BRUT
    SORTIES = C.RACINE / "outputs"
FIG, TAB = SORTIES / "figures", SORTIES / "tables"
TAB.mkdir(parents=True, exist_ok=True)
print("Données :", DOSSIER_DONNEES)
""")

# ==========================================================================
md("""
## 2. Axe 2 : construction du jeu de données multimodal

Les CSV bruts sont produits par `src/extraction_gee.py`. Une valeur vide =
observation absente (nuage, pas de passage). Ces absences **naturelles** sont
conservées pour mesurer la disponibilité réelle de chaque modalité.
""")
code("""
jeu = P.construire_jeu(DOSSIER_DONNEES)
C.DOSSIER_PROPRE.mkdir(parents=True, exist_ok=True)
if not SYNTHETIQUE:
    jeu.to_csv(C.DOSSIER_PROPRE / "jeu_multimodal.csv", index=False)

print(f"{jeu['point_id'].nunique()} points x {jeu['date'].nunique()} périodes "
      f"= {len(jeu)} lignes")
print("Points par classe WorldCover :",
      jeu.drop_duplicates('point_id')['classe_sol'].value_counts().to_dict())
jeu[C.VARIABLES + [C.CIBLE]].describe().T
""")

md("""
### 2.1 Disponibilité naturelle des modalités

`m_<groupe>` = 1 si l'acquisition est disponible. `complet` = toutes les
variables d'entrée **et** la cible sont observées.
""")
code("""
dispo = P.resume_disponibilite(jeu)
display(dispo)
dispo.to_csv(TAB / "disponibilite_naturelle.csv")
F.disponibilite_naturelle(jeu, FIG); plt.show()
""")

code("""
exemple = jeu.loc[jeu["classe_sol"] == 40, "point_id"].iloc[0]
F.series_exemple(jeu, exemple, FIG); plt.show()
""")

md("""
### 2.2 Ensembles d'entraînement, validation et test

Découpage **temporel** (train 2019–2022, val 2023, test 2024) **et spatial**
(blocs de ~5 km réservés à la validation et au test).

Le **jeu de test de référence** = lignes complètes du test. Il reste
identique pour tous les scénarios : seules les entrées sont dégradées,
jamais la cible.
""")
code("""
complet = jeu[jeu["complet"]]
train = complet[complet["ensemble"] == "train"].reset_index(drop=True)
val = complet[complet["ensemble"] == "val"].reset_index(drop=True)
test = complet[complet["ensemble"] == "test"].reset_index(drop=True)

taille = pd.DataFrame({
    "lignes": [len(train), len(val), len(test)],
    "points": [d["point_id"].nunique() for d in (train, val, test)],
    "blocs": [d["bloc"].nunique() for d in (train, val, test)],
    "années": [sorted(d["annee"].unique()) for d in (train, val, test)],
}, index=["train", "val", "test"])
display(taille)

# Vérifications d'absence de fuite
assert set(train["bloc"]).isdisjoint(test["bloc"]) or C.MODE_DECOUPAGE == "temporel"
assert train["date"].max() < val["date"].min() < test["date"].min()
assert not test[C.VARIABLES + [C.CIBLE]].isna().any().any()
print("Contrôles OK : ensembles disjoints, test de référence complet.")
""")

# ==========================================================================
md("""
## 3. Axe 3 : modèles de référence (scénario A, données complètes)

- **Persistance** : NDVI(t+1) = NDVI(t). Tout modèle utile doit faire mieux.
- **Climatologie** : NDVI moyen par classe de sol et période de l'année
  (aucune observation). C'est le plancher quand tout manque.
- **Régression linéaire**, **Random Forest** (hyperparamètres choisis sur la
  validation), **MLP** (extension), **HistGradientBoosting** (option).
""")
code("""
params_rf, grille_rf = X.regler_rf(train, val)
print("Meilleurs hyperparamètres RF (validation) :", params_rf)
display(grille_rf.head(5))
grille_rf.to_csv(TAB / "reglage_rf_validation.csv", index=False)
""")
code("""
modeles_ref = {
    "persistance": X.Persistance().fit(train),
    "climatologie": X.Climatologie().fit(train),
    "linéaire": X.ModeleRobuste(X.creer_estimateur("lineaire")).fit(train),
    "RF": X.ModeleRobuste(X.creer_estimateur("rf", **params_rf)).fit(train),
    "MLP": X.ModeleRobuste(X.creer_estimateur("mlp")).fit(train),
    "HGB": X.ModeleRobuste(X.creer_estimateur("hgb")).fit(train),
}

lignes = []
for nom, m in modeles_ref.items():
    for ens, d in (("val", val), ("test", test)):
        lignes.append({"modèle": nom, "ensemble": ens,
                       **X.metriques(d[C.CIBLE], m.predict(d))})
perf_ref = pd.DataFrame(lignes).pivot(index="modèle", columns="ensemble")
display(perf_ref)
perf_ref.to_csv(TAB / "performances_reference.csv")
""")
code("""
F.predictions(test[C.CIBLE], modeles_ref["RF"].predict(test),
              "Random Forest - test, scénario A", FIG, "pred_vs_obs_rf"); plt.show()
""")
code("""
# Sauvegarde du modèle de référence (livrable) : RF entraîné sur données complètes
import joblib
DOSSIER_MODELES = SORTIES / "modeles"
DOSSIER_MODELES.mkdir(parents=True, exist_ok=True)
joblib.dump({"modele": modeles_ref["RF"], "variables": C.VARIABLES,
             "cible": C.CIBLE, "hyperparametres": params_rf},
            DOSSIER_MODELES / "rf_reference.joblib", compress=3)
print("Modèle sauvegardé :", DOSSIER_MODELES / "rf_reference.joblib")
""")

md("""
### 3.1 Quelle modalité apporte le plus d'information ?

Importance par permutation d'une **modalité entière** sur le test (RF
entraîné sur données complètes). Une hausse forte de RMSE = le modèle dépend
fortement de cette modalité.
""")
code("""
imp = X.importance_par_modalite(modeles_ref["RF"], test)
display(imp.groupby("modalite")["hausse_RMSE"].agg(["mean", "std"]))
F.importance(imp, FIG); plt.show()
""")

# ==========================================================================
md("""
## 4. Axe 4 : simulation des données manquantes

Modèles entraînés **sur données complètes**. Au test, les valeurs absentes sont
remplacées par la moyenne d'entraînement (seule option pour un modèle qui n'a
jamais vu d'absence).

| Code | Type d'absence | Description |
|---|---|---|
| A | aucune | référence |
| B80…B20 | **observations** | images optiques supprimées aléatoirement (80…20 % gardées) ; 5 tirages |
| R80…R20 | **observations** | acquisitions radar supprimées aléatoirement ; 5 tirages |
| C, D, E | **modalité** | optique / radar / climat absent pour toutes les lignes |
| F1, F2, F3 | **2 modalités** | combinaisons de deux modalités absentes |
| V1, V2 | **variables** | EVI supprimé ; polarisation VH supprimée |

**En entraînement :** aucune absence simulée (données complètes).
**En test :** absences simulées selon le scénario, sur le même jeu de référence.
""")
code("""
SCENARIOS = (["A"] + [f"B{int(t*100)}" for t in X.TAUX_DISPO]
             + [f"R{int(t*100)}" for t in X.TAUX_DISPO]
             + ["C", "D", "E", "F1", "F2", "F3", "V1", "V2"])

res_ax4 = X.evaluer_scenarios(modeles_ref, test, SCENARIOS, n_rep=5)
res_ax4.to_csv(TAB / "axe4_resultats_bruts.csv", index=False)
resume_ax4 = X.resumer(res_ax4)
resume_ax4.to_csv(TAB / "axe4_resume.csv", index=False)

display(resume_ax4[resume_ax4["modele"] == "RF"]
        [["scenario", "description", "MAE", "RMSE", "RMSE_std", "R2",
          "degr_RMSE_%", "delta_R2"]].round(4))
""")
code("""
F.barres_scenarios(resume_ax4, ["linéaire", "RF", "MLP", "climatologie"],
                   ["A", "B40", "C", "D", "E", "F1", "F2", "F3", "V1", "V2"],
                   FIG, "axe4_scenarios"); plt.show()
F.carte_chaleur(resume_ax4[resume_ax4["modele"] != "persistance"],
                dossier=FIG, nom="axe4_degradation", ordre=SCENARIOS,
                colonnes=["linéaire", "RF", "MLP", "HGB"]); plt.show()
""")
code("""
F.courbe_disponibilite(res_ax4[res_ax4["modele"].isin(["linéaire", "RF", "MLP"])],
                       "B", FIG, "axe4_courbe_optique"); plt.show()
F.courbe_disponibilite(res_ax4[res_ax4["modele"].isin(["linéaire", "RF", "MLP"])],
                       "R", FIG, "axe4_courbe_radar"); plt.show()
""")

md("""
### 4.1 Absence subie vs modèle spécialisé

Si l'on savait à l'avance qu'une modalité manquerait, on pourrait entraîner un
modèle **sans** elle. L'écart entre ce modèle spécialisé (borne haute) et le
modèle complet imputé mesure le **coût de la non-robustesse**.
""")
code("""
res_spe = X.modeles_specialises("rf", train, test, params_rf)
comp = (pd.concat([res_ax4[res_ax4["modele"] == "RF"], res_spe])
        .pipe(X.resumer)
        .pivot(index="scenario", columns="modele", values="RMSE"))
comp["écart_%"] = 100 * (comp["RF"] / comp["rf spécialisé"] - 1)
display(comp.dropna().round(4))
comp.to_csv(TAB / "axe4_vs_specialise.csv")
""")

# ==========================================================================
md("""
## 5. Axe 5 : stratégies d'amélioration de la robustesse

Pour le Random Forest et le MLP, on compare :

1. **complet** : entraîné sur données complètes, absences imputées par la moyenne ;
2. **augmenté** : entraîné avec des absences simulées (chaque modalité retirée
   avec p = 0,25, chaque image retirée avec p = 0,2 ; 3 copies + l'original) ;
3. **augmenté + masques** : comme 2, avec en plus les indicateurs de
   disponibilité `m_optique_t, m_optique_lag, m_radar_t, m_radar_lag, m_climat`.
4. *(option)* **HGB natif** : HistGradientBoosting qui gère les valeurs
   manquantes sans imputation, entraîné sur le jeu augmenté.

Les absences d'entraînement (graine 1000) sont tirées indépendamment de
celles du test (graines 2024+).
""")
code("""
train_aug = X.augmenter(train, n_copies=3, p_modalite=0.25, p_obs=0.2)
print(f"Jeu augmenté : {len(train_aug)} lignes")
print((train_aug[C.MASQUES].mean() * 100).round(1).to_string())
""")
code("""
strategies = {
    "RF complet": modeles_ref["RF"],
    "RF augmenté": X.ModeleRobuste(X.creer_estimateur("rf", **params_rf)).fit(train_aug),
    "RF augmenté+masques": X.ModeleRobuste(X.creer_estimateur("rf", **params_rf),
                                           masques=True).fit(train_aug),
    "MLP complet": modeles_ref["MLP"],
    "MLP augmenté": X.ModeleRobuste(X.creer_estimateur("mlp")).fit(train_aug),
    "MLP augmenté+masques": X.ModeleRobuste(X.creer_estimateur("mlp"),
                                            masques=True).fit(train_aug),
    "HGB natif+masques": X.ModeleRobuste(X.creer_estimateur("hgb"), masques=True,
                                         imputer=False).fit(train_aug),
}
res_ax5 = X.evaluer_scenarios(strategies, test, SCENARIOS, n_rep=5)
res_ax5.to_csv(TAB / "axe5_resultats_bruts.csv", index=False)
resume_ax5 = X.resumer(res_ax5)
resume_ax5.to_csv(TAB / "axe5_resume.csv", index=False)

piv = resume_ax5.pivot(index="scenario", columns="modele", values="RMSE")
piv = piv.loc[SCENARIOS, list(strategies)]
display(piv.round(4))
""")
code("""
F.carte_chaleur(resume_ax5, valeur="RMSE", dossier=FIG, nom="axe5_rmse",
                ordre=SCENARIOS, colonnes=list(strategies)); plt.show()
F.courbe_disponibilite(res_ax5[res_ax5["modele"].str.startswith("RF")],
                       "B", FIG, "axe5_courbe_optique_rf"); plt.show()
F.barres_scenarios(resume_ax5, ["RF complet", "RF augmenté", "RF augmenté+masques"],
                   ["A", "B40", "C", "D", "E", "F1", "F2", "F3"],
                   FIG, "axe5_scenarios_rf"); plt.show()
""")

md("""
### 5.1 Gain des masques et coût de la robustesse

- **gain des masques** = RMSE(augmenté) − RMSE(augmenté+masques) : > 0 si les
  masques aident ;
- **coût en scénario A** : la robustesse dégrade-t-elle les performances
  quand tout est disponible ?
""")
code("""
gains = pd.DataFrame({
    "RF : gain augmentation": piv["RF complet"] - piv["RF augmenté"],
    "RF : gain masques": piv["RF augmenté"] - piv["RF augmenté+masques"],
    "MLP : gain augmentation": piv["MLP complet"] - piv["MLP augmenté"],
    "MLP : gain masques": piv["MLP augmenté"] - piv["MLP augmenté+masques"],
})
display(gains.round(4))
gains.to_csv(TAB / "axe5_gains.csv")
joblib.dump({"modele": strategies["RF augmenté+masques"], "variables": C.VARIABLES,
             "masques": C.MASQUES, "cible": C.CIBLE},
            DOSSIER_MODELES / "rf_augmente_masques.joblib", compress=3)
""")

# ==========================================================================
md("""
## 6. Synthèse

Tableau final pour le rapport : RMSE, R² et dégradation relative par
scénario, pour les principales configurations.
""")
code("""
synthese = pd.concat([resume_ax4[resume_ax4["modele"].isin(["climatologie", "persistance", "linéaire"])],
                      resume_ax5])
tab_final = synthese.pivot(index=["scenario"], columns="modele",
                           values=["RMSE", "R2", "degr_RMSE_%"])
tab_final = tab_final.reindex(SCENARIOS)
tab_final.to_csv(TAB / "synthese_finale.csv")
display(tab_final["RMSE"].round(4))
print("Tableaux :", TAB)
print("Figures  :", FIG)
""")

md("""
### Questions à traiter dans la discussion (à rédiger à partir des VRAIS résultats)

1. Les performances baissent-elles quand des observations manquent (courbes B et R) ?
   La baisse est-elle linéaire ou brutale ?
2. L'absence d'une modalité complète (C, D, E) a-t-elle un effet différent de
   l'absence partielle d'observations ? Et de la suppression d'une seule variable (V1, V2) ?
3. Quelle modalité est la plus informative ? Comparer l'importance par
   permutation, les scénarios C/D/E et les modèles spécialisés. Penser à
   l'autocorrélation temporelle du NDVI et au délai de réponse de la
   végétation à la pluie.
4. Le RF, le MLP et le modèle linéaire sont-ils sensibles de la même façon ?
5. L'augmentation et les masques améliorent-ils la robustesse ? Avec quel coût
   en scénario A ? Pourquoi les masques aident-ils plus quand l'imputation par
   la moyenne crée des valeurs ambiguës ?
6. Un seul modèle peut-il fonctionner avec toutes les combinaisons de
   modalités ? Comparer à la borne haute des modèles spécialisés.
7. Limites : taille du test, une seule zone, découpage spatial grossier,
   composites de 12 jours, orbites S1 mélangées, cible NDVI elle-même
   affectée par les nuages (seules les cibles observées sont gardées).
""")

# ==========================================================================
nb = nbf.v4.new_notebook()
nb["cells"] = CELLULES
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3",
                                "language": "python"}
nb["metadata"]["language_info"] = {"name": "python"}
sortie = Path(__file__).resolve().parents[1] / "notebooks" / "miniprojet2_robustesse.ipynb"
sortie.parent.mkdir(parents=True, exist_ok=True)
nbf.write(nb, sortie)
print("Notebook écrit :", sortie)
