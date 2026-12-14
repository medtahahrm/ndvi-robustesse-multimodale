"""
Construction du jeu de données multimodal à partir des CSV extraits de GEE.

Étapes (Axe 2 du sujet) :
  1. Fusion observations + métadonnées des points.
  2. Harmonisation temporelle : grille régulière (point x période), les
     périodes sans observation restent présentes avec des valeurs vides.
  3. Variables dérivées : rapport VH/VV, cumuls de pluie, retards (t-1),
     saisonnalité.
  4. Cible : NDVI observé à la période suivante (t+1). Aucune variable
     d'entrée ne provient de la période t+1 -> pas de fuite.
  5. Masques de disponibilité naturelle (1 = observé, 0 = absent).
  6. Découpage train / validation / test temporel et spatial (par blocs).

L'harmonisation spatiale est faite à l'extraction : chaque point est un
tampon de 20 m ; les produits grossiers (CHIRPS ~5 km, ERA5-Land ~9 km) sont
lus au pixel qui contient le point.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from src import config as C


def charger_brut(dossier: Path = C.DOSSIER_BRUT) -> pd.DataFrame:
    obs_f = dossier / "observations.csv"
    pts_f = dossier / "points.csv"
    if not obs_f.exists():
        fichiers = sorted(dossier.glob("miniprojet2_*.csv"))  # exports Drive
        if not fichiers:
            raise FileNotFoundError(
                f"Aucune donnée dans {dossier}. Lancer d'abord "
                "`python -m src.extraction_gee --projet <ID>`.")
        obs = pd.concat([pd.read_csv(f) for f in fichiers], ignore_index=True)
    else:
        obs = pd.read_csv(obs_f)
    pts = pd.read_csv(pts_f)
    df = obs.merge(pts, on="point_id", how="left")
    df["date"] = pd.to_datetime(df["date"])
    return df


def _grille_reguliere(df: pd.DataFrame) -> pd.DataFrame:
    """Garantit une ligne par (point, période), même si une période manque."""
    dates = pd.DatetimeIndex(sorted(df["date"].unique()))
    pts = df[["point_id", "lon", "lat", "classe_sol"]].drop_duplicates("point_id")
    grille = pts.merge(pd.DataFrame({"date": dates}), how="cross")
    cols = ["point_id", "date"] + [c for c in df.columns
                                   if c not in ("point_id", "date", "lon",
                                                "lat", "classe_sol")]
    return grille.merge(df[cols], on=["point_id", "date"], how="left")


def nettoyer(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # Absence d'observation valide => valeur manquante (et non 0)
    if "n_s2" in df:
        df.loc[df["n_s2"].fillna(0) < 1, ["NDVI", "EVI"]] = np.nan
    if "n_s1" in df:
        df.loc[df["n_s1"].fillna(0) < 1, ["VV", "VH"]] = np.nan
    # Valeurs physiquement impossibles
    df.loc[~df["NDVI"].between(-1, 1), "NDVI"] = np.nan
    df.loc[~df["EVI"].between(-1, 2.5), "EVI"] = np.nan
    df.loc[~df["VV"].between(-30, 5), ["VV", "VH"]] = np.nan
    df.loc[df["precip"] < 0, "precip"] = np.nan
    return df


def ajouter_variables(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["point_id", "date"]).reset_index(drop=True)
    g = df.groupby("point_id", sort=False)

    df["VH_VV"] = df["VH"] - df["VV"]  # rapport en dB = différence
    df["NDVI_lag1"] = g["NDVI"].shift(1)
    df["VV_lag1"] = g["VV"].shift(1)
    df["VH_lag1"] = g["VH"].shift(1)
    # Cumuls de pluie : effet retardé de la pluie sur la végétation
    df["precip_cum3"] = g["precip"].transform(
        lambda s: s.rolling(3, min_periods=3).sum())
    df["precip_cum6"] = g["precip"].transform(
        lambda s: s.rolling(6, min_periods=6).sum())

    milieu = df["date"] + pd.Timedelta(days=C.PAS_JOURS / 2)
    doy = milieu.dt.day_of_year
    df["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    df["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    df["periode_annee"] = ((doy - 1) // C.PAS_JOURS).astype(int)
    df["annee"] = df["date"].dt.year

    # Cible : NDVI observé à t+1 (jamais utilisé en entrée)
    df[C.CIBLE] = g["NDVI"].shift(-1)
    return df


def calculer_masques(df: pd.DataFrame) -> pd.DataFrame:
    """m_<groupe> = 1 si l'acquisition du groupe est disponible (au moins une
    de ses variables observée), 0 si l'acquisition entière manque.

    Ainsi, la suppression d'UNE variable (ex. EVI) ne fait pas croire au
    modèle que toute l'image optique est absente."""
    for groupe, variables in C.GROUPES_OBS.items():
        df[f"m_{groupe}"] = df[variables].notna().any(axis=1).astype(int)
    return df


def ajouter_masques(df: pd.DataFrame) -> pd.DataFrame:
    df = calculer_masques(df)
    df["complet"] = (df[C.VARIABLES].notna().all(axis=1)
                     & df[C.CIBLE].notna())
    return df


def decouper(df: pd.DataFrame) -> pd.DataFrame:
    """Affecte chaque ligne à train / val / test / exclu."""
    lon0, lat0 = C.ZONE_BBOX[0], C.ZONE_BBOX[1]
    bx = ((df["lon"] - lon0) // C.TAILLE_BLOC_DEG).astype(int)
    by = ((df["lat"] - lat0) // C.TAILLE_BLOC_DEG).astype(int)
    df["bloc"] = bx * 1000 + by

    rng = np.random.default_rng(C.GRAINE)
    blocs = np.array(sorted(df["bloc"].unique()))
    rng.shuffle(blocs)
    n_test = max(1, round(len(blocs) * C.PROP_BLOCS_TEST))
    n_val = max(1, round(len(blocs) * C.PROP_BLOCS_VAL))
    blocs_test = set(blocs[:n_test])
    blocs_val = set(blocs[n_test:n_test + n_val])
    groupe_bloc = df["bloc"].map(
        lambda b: "test" if b in blocs_test else "val" if b in blocs_val
        else "train")

    annee = df["annee"]
    ens = pd.Series("exclu", index=df.index)
    if C.MODE_DECOUPAGE == "spatio-temporel":
        ens[annee.isin(C.ANNEES_TRAIN) & (groupe_bloc == "train")] = "train"
        ens[annee.isin(C.ANNEES_VAL) & (groupe_bloc == "val")] = "val"
        ens[annee.isin(C.ANNEES_TEST) & (groupe_bloc == "test")] = "test"
    else:
        ens[annee.isin(C.ANNEES_TRAIN)] = "train"
        ens[annee.isin(C.ANNEES_VAL)] = "val"
        ens[annee.isin(C.ANNEES_TEST)] = "test"
    # Sécurité : la cible de la dernière période d'une année appartient à
    # l'année suivante ; on retire ces lignes de bord pour éviter toute
    # fuite entre ensembles.
    date_cible = df["date"] + pd.Timedelta(days=C.PAS_JOURS)
    ens[(date_cible.dt.year != annee)] = "exclu"
    df["ensemble"] = ens
    return df


def construire_jeu(dossier: Path = C.DOSSIER_BRUT) -> pd.DataFrame:
    df = charger_brut(dossier)
    df = _grille_reguliere(df)
    df = nettoyer(df)
    df = ajouter_variables(df)
    df = ajouter_masques(df)
    df = decouper(df)
    return df


def resume_disponibilite(df: pd.DataFrame) -> pd.DataFrame:
    """Taux de disponibilité naturelle de chaque groupe, par ensemble."""
    return (df.groupby("ensemble")[C.MASQUES + ["complet"]].mean()
            .mul(100).round(1))


if __name__ == "__main__":
    jeu = construire_jeu()
    C.DOSSIER_PROPRE.mkdir(parents=True, exist_ok=True)
    jeu.to_csv(C.DOSSIER_PROPRE / "jeu_multimodal.csv", index=False)
    print(resume_disponibilite(jeu))
