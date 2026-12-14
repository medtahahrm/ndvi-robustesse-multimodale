"""
Modèles, scénarios de données manquantes et stratégies de robustesse
(Axes 3, 4 et 5 du sujet).

Trois types d'absence, volontairement distingués :
  - suppression de VARIABLES  : une variable n'existe plus du tout (ex. EVI
    jamais calculé, VH absent si acquisition mono-polarisation) ;
  - absence d'OBSERVATIONS    : certaines images manquent (nuages, passage
    raté) -> tout le groupe de l'acquisition manque pour ces dates ;
  - absence de MODALITÉ       : toutes les variables d'un capteur manquent
    pour toutes les lignes.

Règles de comparaison :
  - le jeu de test de référence (lignes complètes du test) est le même pour
    tous les scénarios ; on n'y supprime jamais la cible ;
  - les absences simulées en entraînement (augmentation) et en test
    (scénarios) sont générées séparément, avec des graines différentes.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src import config as C
from src.preparation import calculer_masques

# --------------------------------------------------------------------------
# Scénarios
# --------------------------------------------------------------------------
SCENARIOS_MODALITE = {
    "A": [],
    "C": ["optique"],
    "D": ["radar"],
    "E": ["climat"],
    "F1": ["optique", "radar"],
    "F2": ["optique", "climat"],
    "F3": ["radar", "climat"],
}
SCENARIOS_VARIABLE = {
    "V1": ["EVI"],                      # indice non calculé
    "V2": ["VH", "VH_VV", "VH_lag1"],   # radar mono-polarisation (VV seul)
}
DESCRIPTIONS = {
    "A": "Complet (référence)",
    "B": "Observations optiques partielles",
    "R": "Observations radar partielles",
    "C": "Sans optique",
    "D": "Sans radar",
    "E": "Sans climat",
    "F1": "Sans optique ni radar",
    "F2": "Sans optique ni climat",
    "F3": "Sans radar ni climat",
    "V1": "Variable EVI supprimée",
    "V2": "Polarisation VH supprimée",
}
TAUX_DISPO = [0.8, 0.6, 0.4, 0.2]
GROUPES_PAR_MODALITE_OBS = {"B": ("optique_t", "optique_lag"),
                            "R": ("radar_t", "radar_lag")}


def description(scenario: str) -> str:
    if scenario[0] in "BR" and scenario[1:].isdigit():
        return f"{DESCRIPTIONS[scenario[0]]} ({scenario[1:]} % dispo.)"
    return DESCRIPTIONS[scenario]


def retirer_modalites(df, modalites):
    df = df.copy()
    for m in modalites:
        df[C.VARIABLES_MODALITE[m]] = np.nan
    return calculer_masques(df)


def retirer_variables(df, variables):
    df = df.copy()
    df[variables] = np.nan
    return calculer_masques(df)


def supprimer_observations(df, groupe_t, groupe_lag, taux_dispo, rng):
    """Supprime des IMAGES (point, date) avec probabilité 1 - taux_dispo.

    Une image supprimée à la date d fait disparaître le groupe courant de la
    ligne d ET le groupe retardé de la ligne d + 1 période : c'est cohérent
    avec la réalité (la même image sert aux deux)."""
    df = df.copy()
    pas = pd.Timedelta(days=C.PAS_JOURS)
    cles = pd.concat([df[["point_id", "date"]],
                      df[["point_id"]].assign(date=df["date"] - pas)])
    cles = cles.drop_duplicates().reset_index(drop=True)
    cles["garde"] = rng.random(len(cles)) < taux_dispo

    garde_t = df[["point_id", "date"]].merge(cles, how="left")["garde"].to_numpy()
    garde_lag = (df[["point_id"]].assign(date=df["date"] - pas)
                 .merge(cles, how="left")["garde"].to_numpy())
    df.loc[~garde_t, C.GROUPES_OBS[groupe_t]] = np.nan
    df.loc[~garde_lag, C.GROUPES_OBS[groupe_lag]] = np.nan
    return calculer_masques(df)


def appliquer_scenario(df, scenario, rng=None):
    if scenario in SCENARIOS_MODALITE:
        return retirer_modalites(df, SCENARIOS_MODALITE[scenario])
    if scenario in SCENARIOS_VARIABLE:
        return retirer_variables(df, SCENARIOS_VARIABLE[scenario])
    if scenario[0] in GROUPES_PAR_MODALITE_OBS:
        taux = int(scenario[1:]) / 100
        g_t, g_lag = GROUPES_PAR_MODALITE_OBS[scenario[0]]
        return supprimer_observations(df, g_t, g_lag, taux, rng)
    raise ValueError(f"Scénario inconnu : {scenario}")


def est_aleatoire(scenario):
    return scenario[0] in GROUPES_PAR_MODALITE_OBS


# --------------------------------------------------------------------------
# Modèles
# --------------------------------------------------------------------------
def creer_estimateur(nom, **params):
    if nom == "lineaire":
        return make_pipeline(StandardScaler(), LinearRegression())
    if nom == "rf":
        defaut = dict(n_estimators=300, min_samples_leaf=5, max_features=0.6,
                      n_jobs=-1, random_state=C.GRAINE)
        return RandomForestRegressor(**{**defaut, **params})
    if nom == "mlp":
        defaut = dict(hidden_layer_sizes=(64, 32), alpha=1e-3,
                      learning_rate_init=1e-3, max_iter=500,
                      early_stopping=True, n_iter_no_change=20,
                      random_state=C.GRAINE)
        return make_pipeline(StandardScaler(), MLPRegressor(**{**defaut, **params}))
    if nom == "hgb":
        defaut = dict(max_iter=400, learning_rate=0.05, random_state=C.GRAINE)
        return HistGradientBoostingRegressor(**{**defaut, **params})
    raise ValueError(nom)


@dataclass
class ModeleRobuste:
    """Estimateur + gestion explicite des valeurs manquantes.

    - Les variables absentes sont remplacées par la moyenne d'entraînement
      (calculée sur les valeurs observées).
    - Si `masques=True`, les indicateurs m_<groupe> sont ajoutés en entrée :
      le modèle sait alors qu'une valeur est imputée et non observée.
    - `variables` permet d'entraîner un modèle spécialisé sur un sous-ensemble.
    """
    estimateur: object
    variables: list = field(default_factory=lambda: list(C.VARIABLES))
    masques: bool = False
    imputer: bool = True  # False : NaN laissés tels quels (HGB les gère)

    def _matrice(self, df):
        X = df[self.variables].copy()
        if self.imputer:
            X = X.fillna(self.moyennes_)
        if self.masques:
            X = pd.concat([X, df[C.MASQUES]], axis=1)
        return X

    def fit(self, df):
        self.moyennes_ = df[self.variables].mean()
        self.estimateur_ = clone(self.estimateur)
        self.estimateur_.fit(self._matrice(df), df[C.CIBLE])
        return self

    def predict(self, df):
        return self.estimateur_.predict(self._matrice(df))


class Persistance:
    """Référence naïve : NDVI(t+1) = NDVI(t)."""
    def fit(self, df):
        return self

    def predict(self, df):
        return df["NDVI"].to_numpy()


class Climatologie:
    """Référence sans aucune observation : NDVI moyen d'entraînement par
    classe d'occupation du sol et période de l'année."""
    def fit(self, df):
        self.table_ = df.groupby(["classe_sol", "periode_annee"])[C.CIBLE].mean()
        self.global_ = df[C.CIBLE].mean()
        return self

    def predict(self, df):
        idx = pd.MultiIndex.from_frame(df[["classe_sol", "periode_annee"]])
        return self.table_.reindex(idx).fillna(self.global_).to_numpy()


# --------------------------------------------------------------------------
# Augmentation par absences simulées (Axe 5)
# --------------------------------------------------------------------------
def augmenter(df, n_copies=3, p_modalite=0.25, p_obs=0.2, graine=1000):
    """Copies du jeu d'entraînement avec absences aléatoires :
      - chaque modalité est retirée avec la probabilité p_modalite ;
      - chaque groupe d'observation (image t, image t-1) est retiré avec la
        probabilité p_obs.
    La copie d'origine (complète) est conservée. La cible n'est jamais
    modifiée."""
    rng = np.random.default_rng(graine)
    copies = [df]
    for _ in range(n_copies):
        d = df.copy()
        n = len(d)
        for m, groupes in C.MODALITES.items():
            retire_m = rng.random(n) < p_modalite
            for g in groupes:
                retire = retire_m.copy()
                if g != "climat":
                    retire |= rng.random(n) < p_obs
                d.loc[retire, C.GROUPES_OBS[g]] = np.nan
        copies.append(calculer_masques(d))
    return pd.concat(copies, ignore_index=True)


# --------------------------------------------------------------------------
# Évaluation
# --------------------------------------------------------------------------
def metriques(y, yhat):
    return {"MAE": mean_absolute_error(y, yhat),
            "RMSE": float(np.sqrt(mean_squared_error(y, yhat))),
            "R2": r2_score(y, yhat)}


def regler_rf(train, val, grille=None):
    """Petite recherche d'hyperparamètres sur l'ensemble de validation."""
    grille = grille or [dict(min_samples_leaf=l, max_features=f)
                        for l in (2, 5, 10, 20) for f in (0.33, 0.6, 1.0)]
    res = []
    for p in grille:
        m = ModeleRobuste(creer_estimateur("rf", n_estimators=150, **p)).fit(train)
        res.append({**p, **metriques(val[C.CIBLE], m.predict(val))})
    res = pd.DataFrame(res).sort_values("RMSE")
    meilleur = res.iloc[0][["min_samples_leaf", "max_features"]].to_dict()
    meilleur["min_samples_leaf"] = int(meilleur["min_samples_leaf"])
    return meilleur, res


def evaluer_scenarios(modeles, test, scenarios, n_rep=5, graine=2024):
    """Évalue chaque modèle sur chaque scénario appliqué au MÊME test.

    Les scénarios aléatoires sont répétés n_rep fois (graines différentes) ;
    le même tirage est utilisé pour tous les modèles d'une répétition."""
    lignes = []
    for sc in scenarios:
        reps = n_rep if est_aleatoire(sc) else 1
        for r in range(reps):
            rng = np.random.default_rng(graine + r)
            t = appliquer_scenario(test, sc, rng)
            for nom, m in modeles.items():
                if isinstance(m, Persistance) and t["NDVI"].isna().any():
                    continue  # la persistance n'existe pas sans NDVI(t)
                lignes.append({"modele": nom, "scenario": sc, "rep": r,
                               **metriques(t[C.CIBLE], m.predict(t))})
    return pd.DataFrame(lignes)


def resumer(resultats):
    """Moyenne (± écart-type sur les répétitions) + dégradation relative
    par rapport au scénario A du même modèle."""
    agg = (resultats.groupby(["modele", "scenario"])
           .agg(MAE=("MAE", "mean"), RMSE=("RMSE", "mean"),
                RMSE_std=("RMSE", "std"), R2=("R2", "mean"))
           .reset_index())
    ref = agg[agg["scenario"] == "A"].set_index("modele")
    agg["degr_RMSE_%"] = agg.apply(
        lambda r: 100 * (r["RMSE"] / ref.loc[r["modele"], "RMSE"] - 1)
        if r["modele"] in ref.index else np.nan, axis=1)
    agg["delta_R2"] = agg.apply(
        lambda r: r["R2"] - ref.loc[r["modele"], "R2"]
        if r["modele"] in ref.index else np.nan, axis=1)
    agg["description"] = agg["scenario"].map(description)
    return agg


def modeles_specialises(nom_estimateur, train, test, params=None):
    """Pour chaque scénario de modalité/variable, entraîne un modèle SANS les
    variables retirées et l'évalue sur le test (borne haute : ce que l'on
    obtiendrait si l'on savait à l'avance quelle modalité manquerait)."""
    params = params or {}
    lignes = []
    retraits = {**{k: [v for m in ms for v in C.VARIABLES_MODALITE[m]]
                   for k, ms in SCENARIOS_MODALITE.items()},
                **SCENARIOS_VARIABLE}
    for sc, retirees in retraits.items():
        variables = [v for v in C.VARIABLES if v not in retirees]
        m = ModeleRobuste(creer_estimateur(nom_estimateur, **params),
                          variables=variables).fit(train)
        lignes.append({"modele": f"{nom_estimateur} spécialisé",
                       "scenario": sc, "rep": 0,
                       **metriques(test[C.CIBLE], m.predict(test))})
    return pd.DataFrame(lignes)


def importance_par_modalite(modele, test, n_rep=5, graine=7):
    """Importance par permutation d'une modalité ENTIÈRE (toutes ses
    variables permutées ensemble, même permutation des lignes)."""
    rng = np.random.default_rng(graine)
    base = metriques(test[C.CIBLE], modele.predict(test))["RMSE"]
    lignes = []
    for m, variables in C.VARIABLES_MODALITE.items():
        for _ in range(n_rep):
            t = test.copy()
            perm = rng.permutation(len(t))
            t[variables] = t[variables].to_numpy()[perm]
            rmse = metriques(t[C.CIBLE], modele.predict(t))["RMSE"]
            lignes.append({"modalite": m, "hausse_RMSE": rmse - base})
    return pd.DataFrame(lignes)
