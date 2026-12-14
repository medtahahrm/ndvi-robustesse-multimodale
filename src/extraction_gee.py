"""
Extraction des données multimodales avec Google Earth Engine (GEE).

Pour chaque point échantillonné et chaque période de PAS_JOURS jours :
  - Optique (Sentinel-2 SR harmonisé) : NDVI, EVI médians sur les pixels
    sans nuage (masque SCL), + nombre d'observations valides (n_s2).
  - Radar (Sentinel-1 GRD, mode IW) : VV et VH moyens (moyenne en échelle
    linéaire puis reconversion en dB), + nombre d'acquisitions (n_s1).
  - Climat : cumul de précipitations CHIRPS (mm) et température moyenne
    ERA5-Land (°C).

Une valeur vide dans le CSV = observation absente (nuages, pas de passage).
Ces absences "naturelles" sont conservées : elles servent à construire les
masques de disponibilité.

Utilisation (une fois `earthengine authenticate` fait) :

    python -m src.extraction_gee --projet MON_PROJET_GCP --mode direct
    python -m src.extraction_gee --projet MON_PROJET_GCP --mode drive

  - mode "direct" : télécharge période par période dans data/raw/ (simple,
    plus lent, aucun passage par Google Drive).
  - mode "drive"  : lance un export par année vers Google Drive (dossier
    GEE_miniprojet2) ; il faut ensuite copier les CSV dans data/raw/.
"""

import argparse
import datetime as dt

import ee
import pandas as pd

from src import config as C

BANDES_SORTIE = ["NDVI", "EVI", "n_s2", "VV", "VH", "n_s1", "precip", "temp"]


# --------------------------------------------------------------------------
# Échantillonnage des points
# --------------------------------------------------------------------------
def echantillonner_points(zone):
    """Échantillonnage stratifié sur ESA WorldCover 2021 (10 m)."""
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    classes = list(C.CLASSES_WORLDCOVER)
    nombres = [C.CLASSES_WORLDCOVER[c] for c in classes]
    pts = wc.stratifiedSample(
        numPoints=0,
        classBand="Map",
        region=zone,
        scale=10,
        seed=C.GRAINE,
        classValues=classes,
        classPoints=nombres,
        geometries=True,
    )
    info = pts.getInfo()["features"]
    lignes = []
    for i, f in enumerate(info):
        lon, lat = f["geometry"]["coordinates"]
        lignes.append({"point_id": i, "lon": lon, "lat": lat,
                       "classe_sol": f["properties"]["Map"]})
    return pd.DataFrame(lignes)


def points_vers_ee(df_points):
    feats = [
        ee.Feature(ee.Geometry.Point([r.lon, r.lat]).buffer(C.RAYON_POINT_M),
                   {"point_id": int(r.point_id)})
        for r in df_points.itertuples()
    ]
    return ee.FeatureCollection(feats)


# --------------------------------------------------------------------------
# Prétraitement par capteur
# --------------------------------------------------------------------------
def prep_s2(img):
    scl = img.select("SCL")
    # 4 = végétation, 5 = sol nu, 6 = eau. On exclut nuages, ombres, neige.
    valide = scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6))
    r = img.select(["B2", "B4", "B8"]).divide(10000)
    ndvi = r.normalizedDifference(["B8", "B4"]).rename("NDVI")
    evi = r.expression(
        "2.5 * (N - R) / (N + 6 * R - 7.5 * B + 1)",
        {"N": r.select("B8"), "R": r.select("B4"), "B": r.select("B2")},
    ).rename("EVI")
    return ndvi.addBands(evi).updateMask(valide).toFloat()


def prep_s1(img):
    db = img.select(["VV", "VH"])
    # Masque des bords de fauchée (valeurs aberrantes très faibles)
    db = db.updateMask(db.select("VV").gt(-30))
    return ee.Image(10).pow(db.divide(10)).toFloat()  # dB -> linéaire


def image_vide(bandes):
    """Image entièrement masquée : évite les erreurs quand une période n'a
    aucune acquisition (le résultat sera simplement vide)."""
    return (ee.Image.constant([0] * len(bandes)).rename(bandes)
            .toFloat().updateMask(ee.Image(0)))


def image_periode(debut, zone):
    d0 = ee.Date(debut)
    d1 = d0.advance(C.PAS_JOURS, "day")

    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterBounds(zone).filterDate(d0, d1)
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 90))
          .map(prep_s2)
          .merge(ee.ImageCollection([image_vide(["NDVI", "EVI"])])))
    optique = s2.median().addBands(s2.select("NDVI").count().rename("n_s2"))

    s1 = (ee.ImageCollection("COPERNICUS/S1_GRD")
          .filterBounds(zone).filterDate(d0, d1)
          .filter(ee.Filter.eq("instrumentMode", "IW"))
          .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
          .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
          .map(prep_s1)
          .merge(ee.ImageCollection([image_vide(["VV", "VH"])])))
    radar = (s1.mean().log10().multiply(10)
             .addBands(s1.select("VV").count().rename("n_s1")))

    precip = (ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")
              .filterDate(d0, d1).select("precipitation")
              .merge(ee.ImageCollection([image_vide(["precipitation"])]))
              .sum().rename("precip"))
    # Si aucune image CHIRPS n'existe, sum() renvoie 0 : on masque ce cas.
    n_chirps = (ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")
                .filterDate(d0, d1).size())
    precip = precip.updateMask(ee.Image.constant(n_chirps).gt(0))

    temp = (ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR")
            .filterDate(d0, d1).select("temperature_2m")
            .merge(ee.ImageCollection([image_vide(["temperature_2m"])]))
            .mean().subtract(273.15).rename("temp"))

    return (optique.addBands(radar).addBands(precip).addBands(temp)
            .select(BANDES_SORTIE).set("date", d0.format("YYYY-MM-dd")))


def reduire_periode(debut, points, zone):
    img = image_periode(debut, zone)
    fc = img.reduceRegions(collection=points, reducer=ee.Reducer.mean(),
                           scale=10, tileScale=4)
    return fc.map(lambda f: f.set("date", img.get("date")))


# --------------------------------------------------------------------------
# Dates des périodes
# --------------------------------------------------------------------------
def debuts_periodes():
    d = dt.date.fromisoformat(C.DATE_DEBUT)
    fin = dt.date.fromisoformat(C.DATE_FIN)
    out = []
    while d + dt.timedelta(days=C.PAS_JOURS) <= fin:
        out.append(d.isoformat())
        d += dt.timedelta(days=C.PAS_JOURS)
    return out


# --------------------------------------------------------------------------
# Modes d'export
# --------------------------------------------------------------------------
def export_direct(points, zone):
    """Téléchargement période par période (reprend là où il s'est arrêté)."""
    dossier = C.DOSSIER_BRUT / "periodes"
    dossier.mkdir(parents=True, exist_ok=True)
    debuts = debuts_periodes()
    for i, debut in enumerate(debuts, 1):
        fichier = dossier / f"periode_{debut}.csv"
        if fichier.exists():
            continue
        fc = reduire_periode(debut, points, zone)
        df = ee.data.computeFeatures(
            {"expression": fc, "fileFormat": "PANDAS_DATAFRAME"})
        df = df.drop(columns=[c for c in df.columns if c == "geo"])
        df.to_csv(fichier, index=False)
        print(f"[{i}/{len(debuts)}] {debut} : {len(df)} lignes")

    tout = pd.concat([pd.read_csv(f) for f in sorted(dossier.glob("*.csv"))],
                     ignore_index=True)
    tout.to_csv(C.DOSSIER_BRUT / "observations.csv", index=False)
    print("Fichier final :", C.DOSSIER_BRUT / "observations.csv")


def export_drive(points, zone):
    debuts = debuts_periodes()
    annees = sorted({d[:4] for d in debuts})
    for a in annees:
        liste = [d for d in debuts if d.startswith(a)]
        fc = ee.FeatureCollection(
            [reduire_periode(d, points, zone) for d in liste]).flatten()
        tache = ee.batch.Export.table.toDrive(
            collection=fc,
            description=f"miniprojet2_{a}",
            folder="GEE_miniprojet2",
            fileFormat="CSV",
            selectors=["point_id", "date"] + BANDES_SORTIE,
        )
        tache.start()
        print(f"Export {a} lancé ({len(liste)} périodes) - id {tache.id}")
    print("Suivre les tâches sur https://code.earthengine.google.com/tasks ;"
          " copier ensuite les CSV dans data/raw/.")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--projet", required=True, help="ID du projet Google Cloud")
    p.add_argument("--mode", choices=["direct", "drive"], default="direct")
    args = p.parse_args()

    ee.Initialize(project=args.projet)
    zone = ee.Geometry.Rectangle(C.ZONE_BBOX)
    C.DOSSIER_BRUT.mkdir(parents=True, exist_ok=True)

    f_points = C.DOSSIER_BRUT / "points.csv"
    if f_points.exists():
        df_points = pd.read_csv(f_points)
    else:
        df_points = echantillonner_points(zone)
        df_points.to_csv(f_points, index=False)
    print(f"{len(df_points)} points :",
          df_points["classe_sol"].value_counts().to_dict())

    points = points_vers_ee(df_points)
    if args.mode == "direct":
        export_direct(points, zone)
    else:
        export_drive(points, zone)


if __name__ == "__main__":
    main()
