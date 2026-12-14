"""
!!! DONNÉES SYNTHÉTIQUES - UNIQUEMENT POUR TESTER LE CODE !!!

Génère des fichiers au même format que l'extraction GEE (observations.csv,
points.csv) afin de vérifier que tout le pipeline s'exécute avant d'avoir
les vraies données. Les résultats obtenus avec ces données N'ONT AUCUNE
valeur scientifique et ne doivent JAMAIS figurer dans le rapport (consigne :
« les résultats ne doivent pas être inventés »).

    python -m src.donnees_synthetiques
"""

import numpy as np
import pandas as pd

from src import config as C

DOSSIER = C.RACINE / "data" / "synthetique"


def generer(graine=0):
    rng = np.random.default_rng(graine)
    lon0, lat0, lon1, lat1 = C.ZONE_BBOX

    pts = []
    for classe, n in C.CLASSES_WORLDCOVER.items():
        for _ in range(n):
            pts.append({"lon": rng.uniform(lon0, lon1),
                        "lat": rng.uniform(lat0, lat1), "classe_sol": classe})
    pts = pd.DataFrame(pts)
    pts.insert(0, "point_id", range(len(pts)))
    pts["irrigue"] = (pts["classe_sol"] == 40) & (rng.random(len(pts)) < 0.3)
    pts["cellule"] = ((pts["lon"] - lon0) // 0.05).astype(int) * 100 + \
        ((pts["lat"] - lat0) // 0.05).astype(int)

    dates = pd.date_range(C.DATE_DEBUT, C.DATE_FIN, freq=f"{C.PAS_JOURS}D")[:-1]
    doy = dates.day_of_year.to_numpy()
    humidite_saison = np.clip(np.cos(2 * np.pi * (doy - 15) / 365), 0, None)
    facteur_annee = {a: rng.uniform(0.5, 1.5) for a in dates.year.unique()}
    fa = np.array([facteur_annee[a] for a in dates.year])

    cellules = pts["cellule"].unique()
    pluie_cell = {c: rng.gamma(0.8, 1, len(dates)) * (18 * humidite_saison * fa + 1)
                  * rng.uniform(0.8, 1.2) for c in cellules}
    nuage_cell = {c: rng.random(len(dates)) < 0.10 + 0.45 * humidite_saison
                  for c in cellules}
    temp = 19 - 9 * np.cos(2 * np.pi * (doy - 15) / 365)
    params = {20: (0.12, 0.15), 30: (0.13, 0.35), 40: (0.15, 0.55)}

    lignes = []
    for p in pts.itertuples():
        pluie = pluie_cell[p.cellule]
        base, amp = params[p.classe_sol]
        sm, veg = 0.2, 0.2
        for i, d in enumerate(dates):
            sm = 0.7 * sm + 0.012 * pluie[i]
            if p.irrigue:
                cible = 0.5 + 0.5 * np.sin(2 * np.pi * (doy[i] - 330) / 365)
            else:
                cible = min(1.0, 1.6 * sm) * (0.4 + 0.6 * humidite_saison[i])
            veg = 0.75 * veg + 0.25 * cible + rng.normal(0, 0.03)
            ndvi = base + amp * np.clip(veg, 0, 1) + rng.normal(0, 0.02)
            n_s2 = 0 if (nuage_cell[p.cellule][i] or rng.random() < 0.05) \
                else rng.integers(1, 4)
            n_s1 = rng.integers(1, 3) if (d.year < 2022 or rng.random() > 0.15) else 0
            lignes.append({
                "point_id": p.point_id, "date": d.date().isoformat(),
                "NDVI": ndvi if n_s2 else np.nan,
                "EVI": 0.62 * ndvi + rng.normal(0, 0.02) if n_s2 else np.nan,
                "n_s2": n_s2,
                "VV": -14 + 5 * sm + 3 * ndvi + rng.normal(0, 0.8) if n_s1 else np.nan,
                "VH": -21 + 3 * sm + 7 * ndvi + rng.normal(0, 0.8) if n_s1 else np.nan,
                "n_s1": n_s1,
                "precip": pluie[i] * rng.uniform(0.9, 1.1),
                "temp": temp[i] + rng.normal(0, 1.5),
            })
    DOSSIER.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(lignes).to_csv(DOSSIER / "observations.csv", index=False)
    pts[["point_id", "lon", "lat", "classe_sol"]].to_csv(DOSSIER / "points.csv",
                                                         index=False)
    print(f"Données SYNTHÉTIQUES écrites dans {DOSSIER} ({len(lignes)} lignes)")


if __name__ == "__main__":
    generer()
