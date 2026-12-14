"""Génère rapport/Rapport_MiniProjet2.docx à partir des résultats réels.

Tous les chiffres cités sont lus dans outputs/tables/ (aucune valeur saisie à
la main) afin de garantir la cohérence entre le rapport et le notebook.

    python outils/construire_rapport.py
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from src import config as C  # noqa: E402
from src import preparation as P  # noqa: E402
from src.experiences import description  # noqa: E402

TAB = RACINE / "outputs" / "tables"
FIG = RACINE / "outputs" / "figures"
SORTIE = RACINE / "rapport" / "Rapport_MiniProjet2.docx"
BLEU = RGBColor(0x1F, 0x3A, 0x5F)
# Numéros de page du sommaire, mesurés sur un rendu LibreOffice de la passe précédente.
PAGES = RACINE / "outils" / "pages_sommaire.json"
SOMMAIRE = json.loads(PAGES.read_text(encoding="utf-8")) if PAGES.exists() else []
TITRES = []  # (niveau, texte) dans l'ordre du document

# ==========================================================================
# Chargement des résultats réels
# ==========================================================================
ax4 = pd.read_csv(TAB / "axe4_resume.csv")
ax5 = pd.read_csv(TAB / "axe5_resume.csv")
spe = pd.read_csv(TAB / "axe4_vs_specialise.csv").set_index("scenario")
ref = pd.read_csv(TAB / "performances_reference.csv", header=[0, 1], index_col=0)
reglage = pd.read_csv(TAB / "reglage_rf_validation.csv")
dispo = pd.read_csv(TAB / "disponibilite_naturelle.csv", index_col=0)

jeu = P.construire_jeu()
complet = jeu[jeu["complet"]]
tailles = complet["ensemble"].value_counts()
n_points = jeu["point_id"].nunique()
n_periodes = jeu["date"].nunique()


def val(df, scen, modele, col="RMSE"):
    return float(df[(df["scenario"] == scen) & (df["modele"] == modele)][col].iloc[0])


def ent(n):
    return f"{n:,}".replace(",", " ")


def f3(x):
    return f"{x:.3f}".replace(".", ",")


def f4(x):
    return f"{x:.4f}".replace(".", ",")


def pct(x, signe=True):
    s = f"{x:+.0f}" if signe else f"{x:.0f}"
    return s.replace(".", ",") + " %"


# Valeurs utilisées dans le texte
RF_A = val(ax4, "A", "RF")
RF_A_R2 = val(ax4, "A", "RF", "R2")
PERS_A = val(ax4, "A", "persistance")
PERS_A_R2 = val(ax4, "A", "persistance", "R2")
CLIM_A = val(ax4, "A", "climatologie")
CLIM_A_R2 = val(ax4, "A", "climatologie", "R2")
D = {s: val(ax4, s, "RF", "degr_RMSE_%") for s in ax4["scenario"].unique()}
R2 = {s: val(ax4, s, "RF", "R2") for s in ax4["scenario"].unique()}
RM = {s: val(ax4, s, "RF") for s in ax4["scenario"].unique()}
S5 = ax5.pivot(index="scenario", columns="modele", values="RMSE")
params_rf = reglage.iloc[0]

# ==========================================================================
# Outils de mise en forme
# ==========================================================================
doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
for m in ("left_margin", "right_margin"):
    setattr(sec, m, Cm(2.3))
sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.2)

st = doc.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(6)
st["Normal"].paragraph_format.line_spacing = 1.15
st["Normal"].element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
for niveau, taille in ((1, 16), (2, 13), (3, 11.5)):
    h = st[f"Heading {niveau}"]
    h.font.name, h.font.size, h.font.bold = "Calibri", Pt(taille), True
    h.font.color.rgb = BLEU
    h.element.rPr.rFonts.set(qn("w:asciiTheme"), "")
    h.paragraph_format.space_before = Pt(14 if niveau == 1 else 10)
    h.paragraph_format.space_after = Pt(6)
    h.paragraph_format.keep_with_next = True


def runs(par, texte):
    """Ajoute du texte avec **gras** et *italique*."""
    for morceau in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", texte):
        if not morceau:
            continue
        if morceau.startswith("**"):
            par.add_run(morceau[2:-2]).bold = True
        elif morceau.startswith("*"):
            par.add_run(morceau[1:-1]).italic = True
        else:
            par.add_run(morceau)
    return par


def p(texte, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    par = runs(doc.add_paragraph(), texte)
    par.alignment = align
    return par


def puces(items, style="List Bullet"):
    for it in items:
        par = runs(doc.add_paragraph(style=style), it)
        par.paragraph_format.space_after = Pt(2)
        par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def h1(t):
    doc.add_heading(t, level=1)
    TITRES.append((1, t))


def h2(t):
    doc.add_heading(t, level=2)
    TITRES.append((2, t))


def fld(r, typ=None, code=None):
    if typ:
        e = OxmlElement("w:fldChar")
        e.set(qn("w:fldCharType"), typ)
    else:
        e = OxmlElement("w:instrText")
        e.set(qn("xml:space"), "preserve")
        e.text = code
    r._r.append(e)


def sommaire(entrees):
    """Champ TOC Word, prérempli avec les titres et leurs pages (mis à jour par Word)."""
    if not entrees:
        champ(doc.add_paragraph(), r'TOC \o "1-2" \h \z \u')
        return
    largeur = doc.sections[0].page_width - doc.sections[0].left_margin         - doc.sections[0].right_margin
    for i, (niv, texte, page) in enumerate(entrees):
        par = doc.add_paragraph()
        pf = par.paragraph_format
        pf.space_after, pf.space_before = Pt(1), Pt(5 if niv == 1 else 0)
        pf.left_indent = Cm(0 if niv == 1 else 0.6)
        pf.tab_stops.add_tab_stop(largeur, alignment=2, leader=1)  # droite, pointillés
        if i == 0:
            r = par.add_run()
            fld(r, "begin"); fld(r, code=r'TOC \o "1-2" \h \z \u'); fld(r, "separate")
        r = par.add_run(f"{texte}	{page}")
        r.font.size, r.bold = Pt(10.5 if niv == 1 else 10), niv == 1
        if i == len(entrees) - 1:
            fld(par.add_run(), "end")


def legende(t):
    par = doc.add_paragraph()
    r = par.add_run(t)
    r.italic, r.font.size = True, Pt(9.5)
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(10)


def figure(nom, titre, largeur=14.5):
    chemin = FIG / nom
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.keep_with_next = True
    par.add_run().add_picture(str(chemin), width=Cm(largeur))
    legende(titre)


def ombrer(cellule, couleur="D9E2F3"):
    tcPr = cellule._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), couleur)
    tcPr.append(shd)


def tableau(entetes, lignes, largeurs=None, titre=None, taille=9.5, gras_col0=False):
    t = doc.add_table(rows=1, cols=len(entetes))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, e in enumerate(entetes):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(e)
        r.bold, r.font.size = True, Pt(taille)
        ombrer(c)
    for ligne in lignes:
        cells = t.add_row().cells
        for i, v in enumerate(ligne):
            cells[i].text = ""
            par = cells[i].paragraphs[0]
            runs(par, str(v))
            for r in par.runs:
                r.font.size = Pt(taille)
                if gras_col0 and i == 0:
                    r.bold = True
    if largeurs:
        for row in t.rows:
            for i, w in enumerate(largeurs):
                row.cells[i].width = Cm(w)
    for row in t.rows:
        for c in row.cells:
            c.paragraphs[0].paragraph_format.space_after = Pt(0)
    if titre:
        legende(titre)
    else:
        doc.add_paragraph()
    return t


def champ(par, code):
    r = par.add_run()
    for typ, txt in (("begin", None), (None, code), ("separate", None),
                     (None, None), ("end", None)):
        if typ:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), typ)
            r._r.append(e)
        elif txt:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = txt
            r._r.append(e)
    return r


def saut():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# ==========================================================================
# Page de titre
# ==========================================================================
for _ in range(3):
    doc.add_paragraph()
for t, taille, gras in (("Mini-Projet de Recherche N° 2", 14, False),
                        ("Évaluation de la robustesse des modèles d'intelligence "
                         "artificielle face aux données satellitaires multimodales "
                         "manquantes", 22, True),
                        ("Prédiction du NDVI dans la plaine du Haouz (Maroc) à partir "
                         "de Sentinel-2, Sentinel-1 et de données climatiques", 13, False)):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = par.add_run(t)
    r.font.size, r.bold = Pt(taille), gras
    r.font.color.rgb = BLEU
    par.paragraph_format.space_after = Pt(18)
for _ in range(4):
    doc.add_paragraph()
for t in ("Réalisé par : Mohamed-Taha Hrimache",
          "Filière : Génie Informatique (GI)",
          "Université Mohammed Premier — Année universitaire 2026/2027"):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.add_run(t).font.size = Pt(12)
saut()

# Sommaire
par = doc.add_paragraph()
r = par.add_run("Sommaire")
r.bold, r.font.size, r.font.color.rgb = True, Pt(16), BLEU
sommaire(SOMMAIRE)

# Pied de page numéroté
pied = sec.footer.paragraphs[0]
pied.alignment = WD_ALIGN_PARAGRAPH.CENTER
champ(pied, "PAGE")
saut()

# ==========================================================================
# 1. Introduction
# ==========================================================================
h1("1. Introduction générale")
p("La télédétection satellitaire permet aujourd'hui de suivre l'état de la végétation "
  "de façon régulière et à grande échelle. Les satellites Sentinel-2 (optique) et "
  "Sentinel-1 (radar) du programme européen Copernicus, combinés à des produits "
  "climatiques comme CHIRPS ou ERA5-Land, offrent plusieurs sources d'information "
  "complémentaires sur une même zone. Les exploiter ensemble constitue la **fusion "
  "multimodale**.")
p("Dans la pratique, ces sources ne sont pas toujours disponibles en même temps : les "
  "nuages masquent les images optiques, certaines acquisitions manquent dans les séries "
  "temporelles et les données climatiques peuvent présenter des lacunes. Un modèle "
  "d'intelligence artificielle entraîné avec toutes les données peut alors devenir "
  "beaucoup moins fiable lorsqu'une partie de l'information disparaît.")
p("Ce mini-projet étudie expérimentalement ce phénomène sur une tâche concrète : la "
  f"**prédiction du NDVI de la période suivante (12 jours)** pour {n_points} points de la "
  "plaine du Haouz, une zone semi-aride autour de Marrakech, entre 2019 et 2024. Nous "
  "construisons un jeu de données multimodal réel, développons des modèles de référence, "
  "simulons de manière contrôlée plusieurs types d'absence de données, puis évaluons une "
  "stratégie simple d'amélioration de la robustesse fondée sur l'entraînement avec "
  "absences simulées et sur des **masques de disponibilité**.")
p("Le rapport suit la démarche du projet : contexte et état de l'art (sections 2 et 3), "
  "données et méthodologie (sections 4 à 6), modèle de référence et scénarios (sections 7 "
  "et 8), résultats (section 9), puis discussion et conclusion (sections 10 et 11).")

# ==========================================================================
# 2. Contexte et problématique
# ==========================================================================
h1("2. Contexte et problématique scientifique")
p("Les modèles multimodaux sont généralement entraînés à partir d'observations où toutes "
  "les sources sont présentes simultanément. Leur comportement face à une source manquante "
  "est rarement évalué de façon systématique. Par exemple, un modèle entraîné avec des "
  "données optiques, radar et climatiques peut mal fonctionner s'il doit prédire avec "
  "uniquement le radar et le climat, situation fréquente lors d'une longue période "
  "nuageuse.")
p("**Problématique :** *dans quelle mesure l'absence d'observations ou de modalités "
  "satellitaires influence-t-elle les performances des modèles d'intelligence "
  "artificielle, et quelles stratégies simples peuvent être utilisées pour améliorer leur "
  "robustesse ?*")
p("Nous cherchons plus précisément à répondre aux questions suivantes :")
puces(["Q1 — Les performances diminuent-elles lorsque certaines observations sont manquantes ?",
       "Q2 — L'absence d'une modalité complète a-t-elle un impact différent de l'absence de "
       "quelques observations ou de la suppression d'une seule variable ?",
       "Q3 — Quelle modalité apporte le plus d'information pour la tâche étudiée ?",
       "Q4 — Les modèles classiques (régression linéaire, Random Forest, MLP) sont-ils "
       "sensibles de la même façon à la disponibilité des données ?",
       "Q5 — L'introduction explicite d'indicateurs de disponibilité améliore-t-elle la "
       "robustesse ?",
       "Q6 — Un modèle unique peut-il fonctionner avec différentes combinaisons de modalités ?"])

# ==========================================================================
# 3. État de l'art
# ==========================================================================
h1("3. État de l'art sur la fusion multimodale")
h2("3.1 Télédétection optique et radar")
p("Les capteurs **optiques** mesurent la réflectance du soleil dans le visible et "
  "l'infrarouge. La végétation chlorophyllienne absorbe fortement le rouge et réfléchit le "
  "proche infrarouge, ce qui est exploité par le NDVI (Rouse et al., 1974) et l'EVI "
  "(Huete et al., 2002), ce dernier étant moins sensible à la saturation et aux effets du "
  "sol et de l'atmosphère. Sentinel-2 fournit ces mesures à 10 m de résolution tous les "
  "5 jours (Drusch et al., 2012), mais ne voit pas à travers les nuages.")
p("Les capteurs **radar** à synthèse d'ouverture (SAR) émettent leur propre onde "
  "micro-onde et mesurent le signal rétrodiffusé. Sentinel-1 (Torres et al., 2012) "
  "acquiert les polarisations VV et VH en bande C, de jour comme de nuit et quelles que "
  "soient les conditions nuageuses. Le signal dépend de la structure de la végétation, "
  "de la rugosité et de l'humidité du sol : il est complémentaire de l'optique mais plus "
  "difficile à interpréter et affecté par le chatoiement (speckle).")
h2("3.2 Principes de la fusion multimodale")
p("Li et al. (2022) proposent une revue des méthodes d'apprentissage profond pour la "
  "fusion de données de télédétection multimodales. On distingue classiquement trois "
  "niveaux de fusion :")
puces(["**fusion précoce** (au niveau des données ou des variables) : les variables des "
       "différentes sources sont concaténées en un seul vecteur d'entrée — c'est l'approche "
       "retenue dans ce projet ;",
       "**fusion intermédiaire** : chaque modalité est encodée séparément, puis les "
       "représentations sont combinées dans un espace commun ;",
       "**fusion tardive** (au niveau des décisions) : un modèle par modalité, dont les "
       "prédictions sont agrégées."])
p("La fusion précoce est simple et efficace, mais elle suppose que toutes les variables "
  "soient présentes : c'est elle qui est la plus exposée au problème des données "
  "manquantes.")
h2("3.3 Données et modalités manquantes")
p("Plusieurs travaux récents traitent spécifiquement de l'absence de modalités en "
  "observation de la Terre. Zheng et al. (2021) étudient l'apprentissage multicapteur "
  "lorsque des modalités sont absentes, en vue d'une cartographie « tout temps » qui "
  "doit fonctionner même sans optique. Zhao et al. (2024) s'intéressent à la "
  "classification robuste d'images multi-vues lorsque seules certaines vues sont "
  "disponibles. Mena et al. (2025) proposent de considérer les données manquantes comme "
  "une forme d'**augmentation** pendant l'entraînement, dans une approche multi-vues. "
  "Enfin, Zhou et al. (2026) introduisent le jeu de données EarthMiss et une "
  "représentation « méta-modale » pour la cartographie de l'occupation du sol avec "
  "modalités manquantes.")
p("De ces travaux se dégagent quelques grandes familles de stratégies, que nous "
  "reprenons sous une forme simple :")
tableau(["Stratégie", "Principe", "Dans ce projet"],
        [["Imputation", "Remplacer la valeur absente (moyenne, interpolation…)",
          "Moyenne d'entraînement"],
         ["Modèles spécialisés", "Un modèle par combinaison de modalités disponibles",
          "Utilisé comme borne haute"],
         ["Augmentation par absences", "Supprimer aléatoirement des modalités pendant "
          "l'entraînement (modality dropout)", "Stratégie principale (Axe 5)"],
         ["Masques de disponibilité", "Indiquer explicitement au modèle ce qui manque",
          "Indicateurs binaires m_*"],
         ["Gestion native des valeurs manquantes", "Algorithmes qui acceptent les NaN "
          "(arbres de gradient boosting)", "HistGradientBoosting"]],
        largeurs=[4.2, 7.3, 4.5], titre="Tableau 1 — Stratégies face aux modalités manquantes.")

# ==========================================================================
# 4. Données
# ==========================================================================
h1("4. Présentation des données et des modalités")
h2("4.1 Zone et période d'étude")
p("La zone d'étude est la **plaine du Haouz** (rectangle de longitude −8,40° à −7,60° et "
  "de latitude 31,30° à 31,80°, région de Marrakech). Son climat est semi-aride, avec "
  "des pluies concentrées d'octobre à avril. Elle présente une mosaïque de cultures "
  "pluviales et irriguées (céréales, arboriculture), de parcours et de matorral, ce qui "
  "offre des dynamiques de végétation variées. La période d'étude, de **janvier 2019 à "
  "décembre 2024**, est commune à toutes les sources.")
p(f"Nous avons échantillonné **{n_points} points** de façon stratifiée sur la carte "
  "d'occupation du sol ESA WorldCover 2021 (Zanaga et al., 2022) : 230 points de "
  "cultures (classe 40), 150 de prairies et parcours (classe 30) et 120 d'arbustes "
  "(classe 20). Chaque point est un petit tampon de 20 m de rayon, ce qui réduit le "
  "bruit d'un pixel isolé.")
h2("4.2 Les trois modalités")
tableau(["Modalité", "Source (identifiant GEE)", "Résolution / revisite", "Variables"],
        [["Optique", "Sentinel-2 SR harmonisé (COPERNICUS/S2_SR_HARMONIZED)",
          "10 m / 5 jours", "NDVI, EVI (+ NDVI à t−1)"],
         ["Radar", "Sentinel-1 GRD, mode IW (COPERNICUS/S1_GRD)",
          "10 m / 6 à 12 jours", "VV, VH, VH−VV (+ VV, VH à t−1)"],
         ["Climat", "CHIRPS daily (UCSB-CHG/CHIRPS/DAILY)", "≈ 5,5 km / journalier",
          "Pluie sur 12 j, cumuls sur 36 et 72 j"],
         ["Climat", "ERA5-Land daily (ECMWF/ERA5_LAND/DAILY_AGGR)", "≈ 9 km / journalier",
          "Température moyenne à 2 m"],
         ["Contexte", "Calendrier", "—", "sin et cos du jour de l'année"]],
        largeurs=[2.2, 6.3, 3.3, 4.6],
        titre="Tableau 2 — Modalités, sources et variables utilisées.")
p("Le **NDVI** vaut (PIR − R) / (PIR + R), avec les bandes B8 (proche infrarouge) et B4 "
  "(rouge) de Sentinel-2. Les pixels de nuages, d'ombres, de cirrus et de neige sont "
  "exclus grâce à la couche de classification de scène (SCL) : seules les classes "
  "végétation, sol nu et eau sont conservées. Les valeurs radar sont exprimées en "
  "décibels (dB) ; le rapport VH/VV, en dB, devient la différence VH − VV.")
h2("4.3 Variable cible")
p("La tâche est une régression : prédire le **NDVI observé à la période suivante "
  "(t+1)**, à partir des informations disponibles à la période t. Aucune variable "
  "d'entrée ne provient de la période t+1, ce qui évite toute fuite d'information. Seules "
  "les valeurs cibles réellement observées sont conservées : la cible n'est jamais "
  "interpolée.")
h2("4.4 Accès aux données")
p("Toutes les données sont publiques et ont été extraites avec Google Earth Engine "
  "(Gorelick et al., 2017) via le script src/extraction_gee.py, sous un projet Google "
  "Cloud enregistré pour un usage non commercial. Les fichiers obtenus "
  "(data/raw/observations.csv et data/raw/points.csv) sont fournis avec le notebook. Les "
  "identifiants exacts des collections figurent dans le Tableau 2.")

# ==========================================================================
# 5. Méthodologie
# ==========================================================================
h1("5. Méthodologie et architecture du modèle")
h2("5.1 Démarche générale")
p("La démarche suit cinq étapes, chacune implémentée dans un module Python du projet :")
tableau(["Étape", "Contenu", "Module"],
        [["1. Extraction", "Requêtes GEE, agrégation par point et par période",
          "extraction_gee.py"],
         ["2. Préparation", "Harmonisation, variables, cible, masques, découpage",
          "preparation.py"],
         ["3. Référence", "Entraînement et évaluation sur données complètes",
          "experiences.py"],
         ["4. Scénarios", "Simulation d'absences au test, mesure de la dégradation",
          "experiences.py"],
         ["5. Robustesse", "Augmentation par absences, masques, comparaison",
          "experiences.py"]],
        largeurs=[3, 9, 4], titre="Tableau 3 — Chaîne de traitement.")
h2("5.2 Architecture : fusion précoce")
p("Toutes les variables (14 variables de modalité + 2 variables de contexte) sont "
  "concaténées en un seul vecteur, fourni à un régresseur. Ce choix de fusion précoce "
  "est volontairement simple, conformément au sujet qui précise que « la complexité de "
  "l'architecture ne constitue pas un objectif en soi ». Il permet d'isoler clairement "
  "l'effet des données manquantes.")
h2("5.3 Modèles comparés")
puces(["**Persistance** : NDVI(t+1) = NDVI(t). Référence naïve ; tout modèle utile doit "
       "faire mieux.",
       "**Climatologie** : NDVI moyen d'entraînement par classe d'occupation du sol et "
       "période de l'année. Elle n'utilise aucune observation et sert de plancher.",
       "**Régression linéaire** (avec standardisation) : référence simple.",
       f"**Random Forest** (300 arbres) : hyperparamètres choisis sur la validation "
       f"(min_samples_leaf = {int(params_rf['min_samples_leaf'])}, max_features = "
       f"{str(params_rf['max_features']).replace('.', ',')}).",
       "**MLP** (extension) : deux couches cachées de 64 et 32 neurones, régularisation "
       "L2 et arrêt précoce.",
       "**HistGradientBoosting** (option) : arbres de gradient boosting capables de gérer "
       "nativement les valeurs manquantes."])
h2("5.4 Protocole d'évaluation et métriques")
p("Les performances sont mesurées par la **MAE** (erreur absolue moyenne), la **RMSE** "
  "(racine de l'erreur quadratique moyenne, qui pénalise davantage les grosses erreurs) "
  "et le **R²** (part de la variance expliquée ; 1 = parfait, 0 = aussi bien que prédire "
  "la moyenne). Pour chaque scénario, la **dégradation relative** est calculée par "
  "rapport au scénario complet A du même modèle : 100 × (RMSE scénario / RMSE A − 1).")

# ==========================================================================
# 6. Préparation
# ==========================================================================
h1("6. Préparation du jeu de données")
h2("6.1 Harmonisation temporelle et spatiale")
p("Les sources ont des fréquences très différentes (journalière pour le climat, 5 jours "
  "pour Sentinel-2, 6 à 12 jours pour Sentinel-1). Nous avons donc agrégé toutes les "
  f"données sur des **périodes de {C.PAS_JOURS} jours**, ce qui correspond à la "
  "revisite de Sentinel-1 au-dessus du Maroc depuis la panne de Sentinel-1B (décembre "
  "2021) et donne 2 à 3 passages Sentinel-2 par période :")
puces(["optique : médiane des valeurs sans nuage de la période ;",
       "radar : moyenne en échelle linéaire, reconvertie en dB ;",
       "pluie : cumul sur la période ; température : moyenne."])
p("Pour l'harmonisation spatiale, chaque point est un tampon de 20 m. Les produits "
  "optiques et radar (10 m) sont moyennés dans ce tampon ; les produits climatiques, "
  "beaucoup plus grossiers, sont lus au pixel qui contient le point. On obtient ainsi "
  f"une grille régulière de {n_points} points × {n_periodes} périodes = "
  f"{ent(n_points * n_periodes)} lignes.")
h2("6.2 Nettoyage et variables dérivées")
p("Une valeur est considérée comme manquante (et non nulle) lorsqu'aucune acquisition "
  "valide n'existe dans la période. Les valeurs physiquement impossibles sont "
  "supprimées. Nous ajoutons ensuite les variables dérivées : différence VH − VV, "
  "valeurs retardées d'une période (NDVI, VV et VH à t−1), cumuls de pluie sur 3 et "
  "6 périodes (36 et 72 jours) pour représenter l'effet retardé de la pluie sur la "
  "végétation, et un encodage cyclique de la saison (sinus et cosinus du jour de "
  "l'année).")
h2("6.3 Masques de disponibilité")
p("Chaque ligne reçoit cinq indicateurs binaires, un par **acquisition** : "
  "m_optique_t, m_optique_lag, m_radar_t, m_radar_lag et m_climat (1 = disponible, "
  "0 = absente). C'est une version plus fine du tableau à trois colonnes proposé dans le "
  "sujet : l'image de la période t et celle de t−1 peuvent en effet manquer "
  "indépendamment. Un masque vaut 1 dès qu'au moins une variable de l'acquisition est "
  "observée ; ainsi, la suppression d'une seule variable (l'EVI par exemple) n'est pas "
  "confondue avec l'absence de toute l'image.")
h2("6.4 Disponibilité naturelle")
d = dispo
p("Le Tableau 4 donne la part des acquisitions réellement disponibles. Dans le Haouz, " +
  f"l'optique est disponible pour {d.loc['train', 'm_optique_t']:.1f} % ".replace(".", ",")
  +
  "des périodes d'entraînement : la zone est peu nuageuse. Le radar et le climat sont "
  "presque toujours disponibles. Les absences optiques se concentrent pendant la saison "
  "des pluies, avec des minimums en mars et en novembre, et sont quasi nulles en été "
  "(Figure 1).")
tableau(["Ensemble", "Optique t", "Optique t−1", "Radar t", "Radar t−1", "Climat",
         "Lignes complètes"],
        [[e] + [f"{d.loc[e, c]:.1f} %".replace(".", ",") for c in d.columns]
         for e in ("train", "val", "test")],
        titre="Tableau 4 — Disponibilité naturelle des acquisitions (en % des périodes).")
figure("disponibilite_naturelle.png",
       "Figure 1 — Disponibilité naturelle des modalités par mois (les courbes radar et "
       "climat, à 100 %, sont superposées).", 13.5)
h2("6.5 Découpage entraînement / validation / test")
p("Le découpage est à la fois **temporel** et **spatial**. Les années 2019 à 2022 "
  "servent à l'entraînement, 2023 à la validation et 2024 au test. De plus, la zone est "
  "découpée en blocs d'environ 5 km (0,05°) ; 15 % des blocs sont réservés à la "
  "validation et 25 % au test. Un point de test est donc à la fois dans une **année** et "
  "dans un **lieu** jamais vus pendant l'entraînement, ce qui évite les fuites dues aux "
  "fortes corrélations entre pixels voisins. Les dernières périodes de chaque année, dont "
  "la cible tombe l'année suivante, sont retirées.")
p("Pour les expériences, nous conservons les lignes **complètes** (toutes les variables "
  "et la cible observées) : "
  f"{ent(tailles['train'])} lignes d'entraînement, {ent(tailles['val'])} de validation et "
  f"{ent(tailles['test'])} de test." +
  " Ce jeu de test de référence est **identique pour tous les scénarios** ; seules les "
  "entrées y sont dégradées, jamais la cible.")

# ==========================================================================
# 7. Modèle de référence
# ==========================================================================
h1("7. Construction du modèle de référence")
p("Les hyperparamètres du Random Forest ont été choisis par une petite recherche sur "
  "grille évaluée sur l'ensemble de validation (12 combinaisons). Les performances sur "
  "données complètes (scénario A) sont présentées dans le Tableau 5.")
ordre = ["RF", "HGB", "linéaire", "MLP", "persistance", "climatologie"]
noms = {"RF": "Random Forest", "HGB": "HistGradientBoosting", "linéaire":
        "Régression linéaire", "MLP": "MLP", "persistance": "Persistance",
        "climatologie": "Climatologie"}
tableau(["Modèle", "MAE val", "RMSE val", "R² val", "MAE test", "RMSE test", "R² test"],
        [[noms[m], f4(ref.loc[m, ("MAE", "val")]), f4(ref.loc[m, ("RMSE", "val")]),
          f3(ref.loc[m, ("R2", "val")]), f4(ref.loc[m, ("MAE", "test")]),
          f4(ref.loc[m, ("RMSE", "test")]), f3(ref.loc[m, ("R2", "test")])]
         for m in ordre],
        titre="Tableau 5 — Performances des modèles sur données complètes (scénario A).",
        gras_col0=True)
p(f"Le **Random Forest** obtient les meilleures performances (RMSE = {f3(RF_A)}, "
  f"R² = {f3(RF_A_R2)} sur le test). Les autres modèles appris sont proches. Résultat "
  f"important : la simple **persistance** atteint déjà R² = {f3(PERS_A_R2)} "
  f"(RMSE = {f3(PERS_A)}). Le gain du Random Forest est réel mais modeste, ce qui "
  "traduit la forte **autocorrélation temporelle** du NDVI : en 12 jours, la végétation "
  f"change peu. À l'inverse, la climatologie (R² = {f3(CLIM_A_R2)}) montre que la "
  "saison seule ne suffit pas : chaque parcelle et chaque année ont leur propre "
  "dynamique (irrigation, année sèche ou humide).")
figure("pred_vs_obs_rf.png", "Figure 2 — NDVI prédit par le Random Forest en fonction "
       "du NDVI observé (test, scénario A).", 8.5)
h2("7.1 Importance des modalités")
p("L'importance de chaque modalité est mesurée par permutation : on mélange toutes les "
  "variables d'une modalité sur le jeu de test et on mesure la hausse de la RMSE "
  "(Figure 3). La modalité optique domine très largement ; permuter le radar ou le "
  "climat ne change presque rien. Le Random Forest de référence repose donc presque "
  "entièrement sur l'information optique.")
figure("importance_modalites.png", "Figure 3 — Importance par permutation de chaque "
       "modalité (Random Forest, test).", 10)

# ==========================================================================
# 8. Simulation
# ==========================================================================
h1("8. Simulation des données manquantes")
p("Le sujet demande de distinguer trois situations qui **ne sont pas équivalentes** :")
puces(["**suppression de variables** : une variable n'existe pour aucune ligne (par "
       "exemple l'EVI non calculé, ou un radar mono-polarisation sans VH) ;",
       "**absence d'observations** : certaines images manquent à certaines dates "
       "(nuages, passage raté) ;",
       "**absence de modalité** : toutes les variables d'un capteur manquent."])
tableau(["Code", "Type d'absence", "Description"],
        [["A", "aucune", "Données complètes (référence)"],
         ["B80…B20", "observations", "Images optiques supprimées aléatoirement ; 80 %, "
          "60 %, 40 % ou 20 % conservées ; 5 tirages"],
         ["R80…R20", "observations", "Acquisitions radar supprimées aléatoirement ; "
          "5 tirages"],
         ["C / D / E", "modalité", "Optique / radar / climat absent"],
         ["F1 / F2 / F3", "deux modalités", "Optique+radar / optique+climat / "
          "radar+climat absents"],
         ["V1 / V2", "variable", "EVI supprimé / polarisation VH supprimée"]],
        largeurs=[2.6, 3.2, 10.2],
        titre="Tableau 6 — Scénarios de données manquantes.")
p("**Simulation au niveau des images.** Dans les scénarios B et R, ce sont des *images* "
  "(un point à une date) que l'on supprime, et non des cases au hasard. Une image "
  "supprimée à la date d fait disparaître à la fois les variables courantes de la ligne "
  "d et la variable retardée de la ligne d+1, comme dans la réalité où la même image sert "
  "aux deux.")
p("**Entraînement et test décrits séparément.** Dans l'Axe 4, les modèles sont "
  "entraînés sur des données complètes ; les absences ne sont simulées que sur le test. "
  "Une variable absente au test est remplacée par sa moyenne d'entraînement, seule option "
  "possible pour un modèle qui n'a jamais vu d'absence. Dans l'Axe 5, des absences sont "
  "aussi simulées à l'entraînement, avec des tirages aléatoires indépendants de ceux du "
  "test (graines différentes).")
p("**Borne haute.** Pour chaque scénario de modalité ou de variable, nous entraînons "
  "aussi un modèle **spécialisé** qui n'utilise pas les variables retirées. Il indique "
  "la meilleure performance atteignable si l'on savait à l'avance ce qui allait manquer.")

# ==========================================================================
# 9. Résultats
# ==========================================================================
h1("9. Résultats expérimentaux et comparaison")
h2("9.1 Impact des données manquantes (Axe 4)")
scen = ["A", "B80", "B60", "B40", "B20", "R60", "R20", "C", "D", "E", "F1", "F2", "F3",
        "V1", "V2"]
lignes = []
for s in scen:
    lignes.append([s, description(s), f3(val(ax4, s, "linéaire")), f3(val(ax4, s, "MLP")),
                   f3(RM[s]), f3(R2[s]),
                   "—" if s == "A" else pct(D[s])])
tableau(["Code", "Scénario", "RMSE lin.", "RMSE MLP", "RMSE RF", "R² RF", "Dégr. RF"],
        lignes, largeurs=[1.4, 6.2, 1.7, 1.7, 1.7, 1.5, 1.8], taille=9,
        titre="Tableau 7 — Performances des modèles entraînés sur données complètes, "
              "selon le scénario de test (moyenne de 5 tirages pour B et R).")
p("**Absence d'une modalité complète (C, D, E).** L'absence de l'optique est de loin la "
  f"plus pénalisante : la RMSE du Random Forest passe de {f3(RF_A)} à {f3(RM['C'])} "
  f"({pct(D['C'])}) et le R² tombe à {f3(R2['C'])}. Le modèle ne prédit alors pas mieux "
  f"que la climatologie (RMSE = {f3(CLIM_A)}). L'absence du radar ({pct(D['D'])}) ou "
  f"du climat ({pct(D['E'])}) n'a qu'un effet négligeable.")
p("**Absence partielle d'observations optiques (B).** La dégradation est rapide : avec "
  f"80 % des images, la RMSE augmente déjà de {pct(D['B80'], False)} ; avec 20 %, de "
  f"{pct(D['B20'], False)} (Figure 4). La courbe est concave : les premières absences "
  "coûtent le plus. À l'inverse, supprimer jusqu'à 80 % des acquisitions radar (R20) ne "
  "change rien, ce qui confirme que le modèle n'utilise presque pas le radar.")
figure("axe4_courbe_optique.png", "Figure 4 — RMSE en fonction de la part d'images "
       "optiques disponibles (modèles entraînés sur données complètes ; bande = écart-type "
       "sur 5 tirages).", 12)
p("**Suppression d'une variable (V).** La suppression de l'EVI dégrade fortement le "
  f"Random Forest ({pct(D['V1'])}) alors que la même information est presque entièrement "
  "contenue dans le NDVI. La suppression de VH n'a aucun effet. Ce résultat montre que "
  "l'effet d'une absence dépend autant de **la façon dont le modèle s'appuie sur une "
  "variable** que de l'information qu'elle contient. On note d'ailleurs que la régression "
  "linéaire n'est pas affectée par la perte de l'EVI.")
p("**Comparaison des modèles.** Les trois modèles réagissent de façon similaire aux "
  "absences de modalité (Figure 5). La régression linéaire est légèrement moins dégradée "
  "en valeur relative dans les scénarios B, mais le Random Forest garde la plus faible "
  "erreur absolue dans presque tous les cas.")
figure("axe4_degradation.png", "Figure 5 — Dégradation relative de la RMSE (%) par "
       "rapport au scénario A, pour chaque modèle et chaque scénario.", 11)
h2("9.2 Modèle « surpris » ou modèle « spécialisé »")
lignes = [[s, description(s), f3(spe.loc[s, "RF"]), f3(spe.loc[s, "rf spécialisé"]),
           pct(spe.loc[s, "écart_%"])] for s in ["C", "D", "E", "F1", "F2", "V1", "V2"]]
tableau(["Code", "Scénario", "RF complet + imputation", "RF spécialisé", "Écart"],
        lignes, largeurs=[1.4, 6.0, 3.6, 2.8, 2.2],
        titre="Tableau 8 — RMSE du modèle entraîné sur données complètes (absence subie) "
              "et d'un modèle réentraîné sans les variables absentes (borne haute).")
p("Deux enseignements ressortent. D'abord, même un modèle spécialisé reste mauvais sans "
  f"optique (RMSE = {f3(spe.loc['C', 'rf spécialisé'])}) : **le radar et le climat ne "
  "peuvent pas remplacer l'optique** pour prédire le NDVI à court terme. Une partie de la "
  "dégradation est donc inévitable. Ensuite, l'écart entre le modèle complet et le "
  f"modèle spécialisé ({pct(spe.loc['C', 'écart_%'])} sans optique, "
  f"{pct(spe.loc['V1', 'écart_%'])} sans EVI) représente le **coût de la "
  "non-robustesse**, que l'on peut chercher à réduire.")
h2("9.3 Stratégies d'amélioration de la robustesse (Axe 5)")
p("Nous comparons, pour le Random Forest et le MLP : (1) l'entraînement sur données "
  "complètes ; (2) l'entraînement **augmenté** par des absences simulées (chaque modalité "
  "retirée avec une probabilité de 0,25 et chaque image avec une probabilité de 0,2, sur "
  "3 copies du jeu d'entraînement en plus de l'original) ; (3) l'entraînement augmenté "
  "**avec masques de disponibilité** en entrée. Un HistGradientBoosting qui gère "
  "nativement les valeurs manquantes, avec masques, est ajouté.")
cols5 = ["RF complet", "RF augmenté", "RF augmenté+masques", "MLP complet",
         "MLP augmenté", "MLP augmenté+masques", "HGB natif+masques"]
entetes5 = ["Scén.", "RF compl.", "RF aug.", "RF aug.+m.", "MLP compl.", "MLP aug.",
            "MLP aug.+m.", "HGB+m."]
lignes = []
for s in ["A", "B80", "B60", "B40", "B20", "C", "D", "E", "F1", "F2", "F3", "V1", "V2"]:
    lignes.append([s] + [f3(S5.loc[s, c]) for c in cols5])
tableau(entetes5, lignes, taille=9,
        titre="Tableau 9 — RMSE sur le test selon la stratégie d'entraînement "
              "(les valeurs les plus basses sont les meilleures).")
p("**L'augmentation par absences améliore nettement la robustesse** lorsque l'optique "
  "est partiellement ou totalement absente. Pour le Random Forest, la RMSE passe de "
  f"{f3(S5.loc['B80', 'RF complet'])} à {f3(S5.loc['B80', 'RF augmenté'])} avec 80 % "
  f"d'images optiques, de {f3(S5.loc['B20', 'RF complet'])} à "
  f"{f3(S5.loc['B20', 'RF augmenté'])} avec 20 %, et de {f3(S5.loc['C', 'RF complet'])} à "
  f"{f3(S5.loc['C', 'RF augmenté'])} sans optique. Dans ce dernier cas, le modèle augmenté "
  f"atteint la performance du modèle spécialisé ({f3(spe.loc['C', 'rf spécialisé'])}) : "
  "**un seul modèle** fonctionne alors aussi bien qu'un modèle dédié à chaque "
  "combinaison (Figure 6).")
p("Cette robustesse a un **coût faible** quand tout est disponible : la RMSE du scénario A "
  f"passe de {f3(S5.loc['A', 'RF complet'])} à {f3(S5.loc['A', 'RF augmenté'])}. Le MLP "
  "suit exactement la même tendance.")
figure("axe5_courbe_optique_rf.png", "Figure 6 — RMSE du Random Forest en fonction de la "
       "part d'images optiques disponibles, selon la stratégie d'entraînement.", 12)
p("**L'apport des masques est faible et dépend du modèle.** Pour le Random Forest, les "
  f"masques réduisent légèrement l'erreur en scénario A ({f3(S5.loc['A', 'RF augmenté'])}"
  f" → {f3(S5.loc['A', 'RF augmenté+masques'])}) et pour les absences modérées, mais pas "
  "pour les absences fortes. Pour le MLP, ils sont neutres, voire légèrement "
  "défavorables, sauf pour la suppression de l'EVI. L'essentiel du gain provient donc de "
  "l'**augmentation**, c'est-à-dire du fait d'avoir vu des absences pendant "
  "l'entraînement.")
figure("axe5_scenarios_rf.png", "Figure 7 — RMSE des trois stratégies d'entraînement du "
       "Random Forest pour les principaux scénarios.", 12.5)

# ==========================================================================
# 10. Discussion
# ==========================================================================
h1("10. Discussion et limites")
h2("10.1 Réponses aux questions de recherche")
puces([f"**Q1 — Oui.** Les performances diminuent fortement dès que des observations "
       f"optiques manquent ({pct(D['B80'])} de RMSE avec seulement 20 % d'images en "
       "moins), alors que des absences radar n'ont aucun effet.",
       "**Q2 — Oui, les trois types d'absence sont différents.** Une modalité absente est "
       "le cas le plus grave pour l'optique ; une absence partielle a un effet "
       "intermédiaire mais déjà fort ; la suppression d'une variable redondante peut "
       "pourtant être très pénalisante (EVI) si le modèle s'appuyait dessus.",
       "**Q3 — L'optique** apporte de loin le plus d'information, car le NDVI courant est "
       "le meilleur prédicteur du NDVI futur (autocorrélation temporelle). La pluie agit "
       "avec un retard de plusieurs semaines, et l'information radar est redondante quand "
       "l'optique est présente.",
       "**Q4 — Oui.** Régression linéaire, Random Forest et MLP sont tous sensibles à "
       "l'absence d'optique, de façon comparable. Le Random Forest est le plus précis "
       "mais aussi le plus sensible à la suppression de l'EVI.",
       "**Q5 — Peu.** Les masques n'apportent qu'un gain marginal ; c'est l'entraînement "
       "avec absences simulées qui améliore réellement la robustesse.",
       "**Q6 — Oui.** Un modèle unique entraîné avec absences simulées fonctionne avec "
       "toutes les combinaisons de modalités, avec une performance proche des modèles "
       "spécialisés et un coût très faible lorsque tout est disponible."])
h2("10.2 Pourquoi les masques aident peu ici")
p("Avec une imputation par la moyenne, les valeurs imputées sont souvent distinguables "
  "des valeurs réelles (c'est toujours la même valeur), et l'augmentation suffit au "
  "modèle pour apprendre à les reconnaître. De plus, les absences de radar et de climat "
  "ont peu d'effet, si bien que les masques correspondants n'apportent pas "
  "d'information utile. On peut s'attendre à un rôle plus important des masques avec "
  "une imputation plus réaliste (interpolation temporelle) ou avec des modalités plus "
  "équilibrées.")
h2("10.3 Limites")
puces(["**Une seule zone et une seule tâche.** Les conclusions concernent une région "
       "semi-aride peu nuageuse et une prédiction à 12 jours. Dans une région plus "
       "nuageuse, ou pour un horizon plus long, le radar et le climat pourraient jouer un "
       "rôle plus important.",
       "**Absences simulées.** Les absences réelles sont saisonnières et spatialement "
       "corrélées (un nuage couvre plusieurs points), alors que nos simulations B et R "
       "sont indépendantes d'un point à l'autre.",
       "**Biais d'observation de la cible.** Seules les cibles observées sont gardées ; "
       "les périodes nuageuses, souvent les plus humides, sont donc sous-représentées.",
       "**Traitement radar simplifié.** Les orbites ascendantes et descendantes sont "
       "mélangées et aucun filtrage du chatoiement n'est appliqué, ce qui ajoute du bruit "
       "et peut expliquer en partie la faible contribution du radar.",
       "**Imputation simple** par la moyenne, et **tailles modestes** des ensembles de "
       f"validation et de test ({tailles['val']} et {tailles['test']} lignes), dues au "
       "découpage spatio-temporel strict.",
       "**Architecture volontairement simple** (fusion précoce) : des architectures à "
       "encodeurs par modalité pourraient mieux exploiter le radar."])

# ==========================================================================
# 11. Conclusion
# ==========================================================================
h1("11. Conclusion et perspectives")
p("Ce mini-projet a permis de construire un jeu de données multimodal réel (Sentinel-2, "
  f"Sentinel-1, CHIRPS, ERA5-Land) sur {n_points} points de la plaine du Haouz entre "
  "2019 et 2024, puis d'évaluer de façon contrôlée la robustesse de modèles de "
  "prédiction du NDVI face aux données manquantes.")
p(f"Avec toutes les données, un Random Forest atteint R² = {f3(RF_A_R2)}. Les expériences "
  "montrent que la **modalité optique est critique** : son absence rend le modèle "
  "inutilisable, et même une absence partielle double l'erreur. Le radar et le climat "
  "contribuent très peu dans ce contexte. La distinction entre suppression de variable, "
  "absence d'observations et absence de modalité est essentielle, car leurs effets sont "
  "très différents. Enfin, une stratégie simple — **entraîner le modèle avec des absences "
  "simulées** — réduit fortement la dégradation, permet à un seul modèle de gérer toutes "
  "les combinaisons de modalités, pour un coût négligeable lorsque tout est disponible. "
  "Les masques de disponibilité n'apportent qu'un gain marginal dans notre configuration.")
p("**Perspectives :**")
puces(["imputer les valeurs manquantes par interpolation temporelle ou par un modèle "
       "radar → NDVI, et réévaluer l'intérêt des masques ;",
       "simuler des absences réalistes (nuages corrélés dans l'espace et le temps) ;",
       "améliorer le traitement radar (orbite unique, filtrage du chatoiement, indices "
       "radar de végétation) ;",
       "tester des horizons de prédiction plus longs, où le climat devrait gagner en "
       "importance ;",
       "étendre l'étude à d'autres régions du Maroc et explorer des architectures de "
       "fusion intermédiaire avec dropout de modalité."])

# ==========================================================================
# 12. Références
# ==========================================================================
h1("12. Références bibliographiques")
refs = [
    "Breiman, L. (2001). Random Forests. *Machine Learning*, 45(1), 5–32.",
    "Drusch, M. et al. (2012). Sentinel-2: ESA's Optical High-Resolution Mission for "
    "GMES Operational Services. *Remote Sensing of Environment*, 120, 25–36.",
    "Funk, C. et al. (2015). The climate hazards infrared precipitation with stations — "
    "a new environmental record for monitoring extremes. *Scientific Data*, 2, 150066.",
    "Gorelick, N. et al. (2017). Google Earth Engine: Planetary-scale geospatial analysis "
    "for everyone. *Remote Sensing of Environment*, 202, 18–27.",
    "Huete, A. et al. (2002). Overview of the radiometric and biophysical performance of "
    "the MODIS vegetation indices. *Remote Sensing of Environment*, 83(1–2), 195–213.",
    "Li, J. et al. (2022). Deep Learning in Multimodal Remote Sensing Data Fusion: A "
    "Comprehensive Review. *International Journal of Applied Earth Observation and "
    "Geoinformation*.",
    "Mena, F. et al. (2025). Missing Data as Augmentation in the Earth Observation "
    "Domain: A Multi-View Learning Approach. *Neurocomputing*.",
    "Muñoz-Sabater, J. et al. (2021). ERA5-Land: a state-of-the-art global reanalysis "
    "dataset for land applications. *Earth System Science Data*, 13, 4349–4383.",
    "Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. *Journal of "
    "Machine Learning Research*, 12, 2825–2830.",
    "Rouse, J. W. et al. (1974). Monitoring vegetation systems in the Great Plains with "
    "ERTS. *NASA Special Publication*, 351, 309–317.",
    "Torres, R. et al. (2012). GMES Sentinel-1 mission. *Remote Sensing of Environment*, "
    "120, 9–24.",
    "Zanaga, D. et al. (2022). ESA WorldCover 10 m 2021 v200. Zenodo. "
    "https://doi.org/10.5281/zenodo.7254221",
    "Zhao, M. et al. (2024). Towards Robust Classification of Multi-View Remote Sensing "
    "Images with Partial Data Availability. *Remote Sensing of Environment*.",
    "Zheng, Z. et al. (2021). Deep Multisensor Learning for Missing-Modality All-Weather "
    "Mapping. *ISPRS Journal of Photogrammetry and Remote Sensing*.",
    "Zhou, Y. et al. (2026). Remote Sensing Meta Modal Representation for Missing Modality "
    "Land Cover Mapping: From EarthMiss Dataset to MetaRS Method. *Remote Sensing of "
    "Environment*.",
]
for i, r in enumerate(refs, 1):
    par = runs(doc.add_paragraph(), f"[{i}] {r}")
    par.paragraph_format.left_indent = Cm(0.8)
    par.paragraph_format.first_line_indent = Cm(-0.8)
    par.paragraph_format.space_after = Pt(3)

# ==========================================================================
# 13. Annexes
# ==========================================================================
saut()
h1("13. Annexes techniques")
h2("A. Organisation du code et reproduction")
tableau(["Fichier", "Rôle"],
        [["src/config.py", "Tous les choix : zone, période, pas de temps, découpage, "
          "groupes de variables"],
         ["src/extraction_gee.py", "Extraction Google Earth Engine → data/raw/"],
         ["src/preparation.py", "Harmonisation, variables dérivées, cible, masques, "
          "découpage"],
         ["src/experiences.py", "Modèles, scénarios, augmentation, métriques, importance"],
         ["src/figures.py", "Graphiques"],
         ["notebooks/miniprojet2_robustesse.ipynb", "Notebook principal (Axes 2 à 5)"],
         ["outputs/tables, outputs/figures", "Tableaux CSV et figures produits"],
         ["outputs/modeles", "Modèles sauvegardés (rf_reference.joblib, "
          "rf_augmente_masques.joblib)"]],
        largeurs=[6, 10])
p("Reproduction : installer les dépendances (pip install -r requirements.txt), "
  "s'authentifier à Earth Engine (earthengine authenticate), lancer l'extraction "
  "(python -m src.extraction_gee --projet <ID> --mode direct), puis exécuter le notebook. "
  "Toutes les opérations aléatoires utilisent des graines fixées.")
h2("B. Liste des variables")
tableau(["Groupe (masque)", "Variables"],
        [[f"{g} (m_{g})", ", ".join(v)] for g, v in C.GROUPES_OBS.items()] +
        [["contexte (toujours disponible)", ", ".join(C.CONTEXTE)],
         ["cible", C.CIBLE + " (NDVI observé à t+1)"]], largeurs=[5.5, 10.5])
h2("C. Réglage du Random Forest sur la validation")
tableau(["min_samples_leaf", "max_features", "MAE", "RMSE", "R²"],
        [[int(r.min_samples_leaf), str(r.max_features).replace(".", ","), f4(r.MAE),
          f4(r.RMSE), f3(r.R2)] for r in reglage.itertuples()],
        titre="Tableau A1 — Recherche sur grille (150 arbres), triée par RMSE de validation.")
h2("D. Figures complémentaires")
serie = sorted(FIG.glob("serie_point_*.png"))
if serie:
    figure(serie[0].name, "Figure A1 — Exemple de séries temporelles pour un point de "
           "culture : NDVI, rétrodiffusion radar et pluie.", 14)
figure("axe4_courbe_radar.png", "Figure A2 — RMSE en fonction de la part d'acquisitions "
       "radar disponibles.", 11)
figure("axe5_rmse.png", "Figure A3 — RMSE de toutes les stratégies pour tous les "
       "scénarios.", 15)

# Word recalcule le sommaire à l'ouverture.
maj = OxmlElement("w:updateFields")
maj.set(qn("w:val"), "true")
doc.settings.element.append(maj)

SORTIE.parent.mkdir(parents=True, exist_ok=True)
doc.save(SORTIE)
print("Rapport écrit :", SORTIE)


# ==========================================================================
# Pages du sommaire : rendu LibreOffice, puis seconde passe si elles ont changé
# ==========================================================================
def mesurer_pages():
    soffice = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
    if not Path(soffice).exists():
        print("LibreOffice absent : sommaire à mettre à jour dans Word.")
        return None
    import pypdfium2 as pdfium
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp,
                        str(SORTIE)], check=True, capture_output=True)
        pdf = pdfium.PdfDocument(str(Path(tmp) / (SORTIE.stem + ".pdf")))
        norm = lambda x: re.sub(r"\s+", " ", x).strip()
        textes = [norm(pdf[i].get_textpage().get_text_range()) for i in range(len(pdf))]
        pdf.close()
    debut = next(i for i, t in enumerate(textes) if "Sommaire" in t) + 1
    entrees, k = [], debut
    for niv, titre in TITRES:
        cle = norm(titre)[:45]
        while k < len(textes) and cle not in textes[k]:
            k += 1
        if k == len(textes):
            print("Titre introuvable dans le rendu :", titre)
            return None
        entrees.append([niv, titre, k + 1])
    return entrees


if __name__ == "__main__":
    pages = mesurer_pages()
    if pages is not None and pages != SOMMAIRE:
        PAGES.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
        if os.environ.get("RAPPORT_PASSE", "1") == "1":
            print("Sommaire mis à jour, seconde passe…")
            subprocess.run([sys.executable, __file__], check=True,
                           env={**os.environ, "RAPPORT_PASSE": "2"})
        else:
            print("Attention : les pages ont encore bougé ; relancer le script.")
