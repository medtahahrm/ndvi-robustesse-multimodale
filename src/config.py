"""
Configuration centrale du mini-projet.

Tous les choix méthodologiques (zone, période, pas de temps, découpage
train/val/test, groupes de variables par modalité) sont regroupés ici pour
qu'ils soient documentés à un seul endroit et faciles à justifier dans le
rapport.
"""

from pathlib import Path

# --------------------------------------------------------------------------
# Chemins
# --------------------------------------------------------------------------
RACINE = Path(__file__).resolve().parents[1]
DOSSIER_BRUT = RACINE / "data" / "raw"          # CSV exportés depuis GEE
DOSSIER_PROPRE = RACINE / "data" / "processed"  # jeu de données final
DOSSIER_FIGURES = RACINE / "outputs" / "figures"
DOSSIER_TABLEAUX = RACINE / "outputs" / "tables"

# --------------------------------------------------------------------------
# Zone et période d'étude
# --------------------------------------------------------------------------
# Plaine du Haouz (région de Marrakech) : climat semi-aride, mosaïque de
# cultures pluviales/irriguées, parcours et matorral.
# Format : [lon_min, lat_min, lon_max, lat_max]
ZONE_BBOX = [-8.40, 31.30, -7.60, 31.80]

DATE_DEBUT = "2019-01-01"
DATE_FIN = "2025-01-01"  # exclue

# Pas de temps de l'agrégation temporelle (jours).
# 12 jours = période de revisite de Sentinel-1 au-dessus du Maroc depuis la
# panne de Sentinel-1B (déc. 2021). Sentinel-2 (5 j) a ainsi 2 à 3
# acquisitions par période, ce qui augmente la chance d'avoir une vue sans
# nuage.
PAS_JOURS = 12

# Classes ESA WorldCover échantillonnées et nombre de points par classe.
# 20 = arbustes (matorral), 30 = prairies/parcours, 40 = cultures.
CLASSES_WORLDCOVER = {20: 120, 30: 150, 40: 230}
RAYON_POINT_M = 20  # petit tampon autour de chaque point (réduit le bruit)

# --------------------------------------------------------------------------
# Découpage train / validation / test
# --------------------------------------------------------------------------
# Temporel : on apprend sur le passé, on teste sur le futur.
ANNEES_TRAIN = [2019, 2020, 2021, 2022]
ANNEES_VAL = [2023]
ANNEES_TEST = [2024]

# Spatial : la zone est découpée en blocs ; des blocs entiers sont réservés
# à la validation et au test pour éviter que des pixels voisins (très
# corrélés) se retrouvent des deux côtés.
TAILLE_BLOC_DEG = 0.05  # ~5 km
PROP_BLOCS_VAL = 0.15
PROP_BLOCS_TEST = 0.25
GRAINE = 42

# "spatio-temporel" : test = blocs jamais vus ET année jamais vue (strict).
# "temporel"        : test = année jamais vue, tous les blocs.
MODE_DECOUPAGE = "spatio-temporel"

# --------------------------------------------------------------------------
# Groupes de variables
# --------------------------------------------------------------------------
# Un "groupe d'observation" = des variables qui proviennent de la MÊME
# acquisition : si l'image manque, tout le groupe manque. C'est à ce niveau
# que l'on simule les absences d'observations et que l'on définit les masques.
GROUPES_OBS = {
    "optique_t": ["NDVI", "EVI"],          # image S2 de la période t
    "optique_lag": ["NDVI_lag1"],          # image S2 de la période t-1
    "radar_t": ["VV", "VH", "VH_VV"],      # acquisition S1 de la période t
    "radar_lag": ["VV_lag1", "VH_lag1"],   # acquisition S1 de la période t-1
    "climat": ["precip", "precip_cum3", "precip_cum6", "temp"],
}

# Une modalité = un ou plusieurs groupes d'observation.
MODALITES = {
    "optique": ["optique_t", "optique_lag"],
    "radar": ["radar_t", "radar_lag"],
    "climat": ["climat"],
}
NOMS_MODALITES = list(MODALITES)

# Variables de modalité (ordre fixe) et variables de contexte (saison),
# toujours disponibles car ce ne sont pas des observations.
VARIABLES_MODALITE = {m: [v for g in gs for v in GROUPES_OBS[g]]
                      for m, gs in MODALITES.items()}
CONTEXTE = ["doy_sin", "doy_cos"]
VARIABLES = [v for m in NOMS_MODALITES for v in VARIABLES_MODALITE[m]] + CONTEXTE
MASQUES = [f"m_{g}" for g in GROUPES_OBS]

CIBLE = "NDVI_t1"  # NDVI observé à la période suivante (t+1)
