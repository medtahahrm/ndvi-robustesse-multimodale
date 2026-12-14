// Génère rapport/Presentation_MiniProjet2.pptx à partir des résultats réels
// (outils/chiffres_presentation.json, produit à partir de outputs/tables/).
//   node outils/construire_presentation.js
const path = require("path");
const pptxgen = require("pptxgenjs");
const R = require("./chiffres_presentation.json");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const SORTIE = path.join(__dirname, "..", "rapport", "Presentation_MiniProjet2.pptx");
const THEME = {
  name: "Haouz",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2A22", lt1: "FFFFFF", dk2: "23472F", lt2: "EEF3EA",
    accent1: "2E6B3F", accent2: "C8913A", accent3: "7FA650",
    accent4: "B5533C", accent5: "5B7F95", accent6: "8C8C8C",
    hlink: "2E6B3F", folHlink: "5B7F95",
  },
};
const H = THEME.colors; // hex (graphiques, tableaux)
const fr = (x, d = 3) => x.toFixed(d).replace(".", ",");
const pct = (x) => (x >= 0 ? "+" : "") + Math.round(x) + " %";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13,33 x 7,5 pouces
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Robustesse des modèles d'IA face aux données satellitaires manquantes";
const C = pres.SchemeColor;

// ---------------------------------------------------------------- layouts
const pied = { text: { text: "Mini-projet n° 2 — Robustesse multimodale",
  options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.text2, isTextBox: true } } };
pres.defineSlideMaster({
  title: "TITRE", background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.6, w: 11.7, h: 2.2,
      fontSize: 42, bold: true, color: C.background1, valign: "bottom" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 4.0, w: 11.7, h: 1.0,
      fontSize: 20, color: C.background2, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "infos", type: "body", x: 0.8, y: 5.6, w: 11.7, h: 1.1,
      fontSize: 14, color: C.background2, valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENU", background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 1.0,
      fontSize: 34, bold: true, color: C.text2, valign: "middle" }, text: "" } },
    pied,
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.text2 },
});
pres.defineSlideMaster({
  title: "FIN", background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 1.0,
      fontSize: 34, bold: true, color: C.background1, valign: "middle" }, text: "" } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.background2 },
});

// ---------------------------------------------------------------- aides
function pastille(s, x, y, txt, couleur, d = 0.6) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: couleur },
    line: { color: couleur }, objectName: "pastille " + txt });
  s.addText(txt, { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: 16,
    bold: true, color: C.background1, margin: 0, isTextBox: true });
}
function carte(s, x, y, w, h, nom, fond = C.background2) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08,
    fill: { color: fond }, line: { color: fond }, objectName: nom });
}
function stat(s, x, y, w, valeur, label, couleur = C.accent1) {
  s.addText(valeur, { x, y, w, h: 0.95, fontSize: 44, bold: true, color: couleur,
    fontFace: THEME.headFontFace, margin: 0, isTextBox: true });
  s.addText(label, { x, y: y + 0.95, w, h: 0.6, fontSize: 14, color: C.text1, margin: 0,
    valign: "top", isTextBox: true });
}
const axes = {
  catAxisLabelColor: H.dk1, valAxisLabelColor: H.dk1, catAxisLabelFontSize: 12,
  valAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  dataLabelFontFace: "+mn-lt", dataLabelFontSize: 12, dataLabelColor: H.dk1,
  titleFontFace: "+mn-lt", legendFontFace: "+mn-lt", legendFontSize: 12,
  valGridLine: { color: "D9DED6", size: 0.5 }, catGridLine: { style: "none" },
};

// ================================================================ 1. Titre
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "TITRE", sectionTitle: "Introduction" });
s.addText("Robustesse des modèles d'IA face aux données satellitaires manquantes",
  { placeholder: "title" });
s.addText("Prédiction du NDVI dans la plaine du Haouz à partir de Sentinel-2, Sentinel-1, "
  + "CHIRPS et ERA5-Land", { placeholder: "body" });
s.addText("Mini-projet de recherche n° 2 · Génie Informatique · 2026/2027\n"
  + "Réalisé par : Mohamed-Taha Hrimache",
  { placeholder: "infos" });
s.addNotes("Bonjour. Notre projet étudie une question pratique : que se passe-t-il quand un "
  + "modèle d'intelligence artificielle qui combine plusieurs sources satellitaires perd une "
  + "partie de ses données ? Nous l'avons étudié sur la prédiction de la végétation (NDVI) "
  + "dans la plaine du Haouz, près de Marrakech.");

// ================================================================ 2. Problème
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Introduction" });
s.addText("Un problème concret : les données manquent", { placeholder: "title" });
const mods = [
  ["O", C.accent1, "Optique — Sentinel-2", "Voit la végétation (NDVI), mais bloqué par les nuages"],
  ["R", C.accent5, "Radar — Sentinel-1", "Traverse les nuages, signal plus difficile à interpréter"],
  ["C", C.accent2, "Climat — CHIRPS, ERA5", "Pluie et température, résolution grossière (5–9 km)"],
];
mods.forEach(([l, col, t, d], i) => {
  const y = 1.65 + i * 1.6;
  carte(s, 0.6, y, 6.1, 1.35, "carte " + t);
  pastille(s, 0.85, y + 0.37, l, col);
  s.addText([{ text: t, options: { bold: true, fontSize: 17, breakLine: true } },
    { text: d, options: { fontSize: 14 } }],
    { x: 1.65, y: y + 0.12, w: 4.9, h: 1.1, color: C.text1, valign: "middle", margin: 0,
      isTextBox: true });
});
carte(s, 7.2, 1.65, 5.5, 4.55, "carte problématique", C.text2);
s.addText([
  { text: "Problématique", options: { bold: true, fontSize: 20, breakLine: true,
    fontFace: THEME.headFontFace } },
  { text: "Dans quelle mesure l'absence d'observations ou de modalités dégrade-t-elle les "
    + "modèles, et comment les rendre plus robustes ?", options: { fontSize: 16,
    italic: true, breakLine: true, paraSpaceAfter: 12 } },
  { text: "Quelle modalité est la plus utile ?", options: { bullet: true, fontSize: 15,
    breakLine: true } },
  { text: "Absence partielle ou totale : même effet ?", options: { bullet: true,
    fontSize: 15, breakLine: true } },
  { text: "Les masques de disponibilité aident-ils ?", options: { bullet: true, fontSize: 15 } },
], { x: 7.5, y: 1.85, w: 4.95, h: 4.15, color: C.background1, valign: "top", margin: 0,
  paraSpaceAfter: 6, isTextBox: true });
s.addNotes("Nous combinons trois sources. L'optique voit directement la végétation mais pas à "
  + "travers les nuages. Le radar passe à travers les nuages mais il est plus difficile à "
  + "interpréter. Le climat donne la pluie et la température. Dans la réalité, ces données ne "
  + "sont pas toujours disponibles en même temps. Notre question : à quel point le modèle se "
  + "dégrade quand une source manque, et comment le rendre plus robuste.");

// ================================================================ 3. Données
pres.addSection({ title: "Données et méthode" });
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Données et méthode" });
s.addText("Les données : 500 points, 6 ans, 3 capteurs", { placeholder: "title" });
[["500", "points dans le Haouz\n(cultures, parcours, arbustes)"],
 ["182", "périodes de 12 jours\n(2019 – 2024)"],
 ["91 000", "lignes extraites avec\nGoogle Earth Engine"],
 ["95 %", "des périodes avec une\nimage optique sans nuage"]].forEach(([v, l], i) =>
  stat(s, 0.6 + i * 3.1, 1.55, 2.9, v, l, i === 3 ? C.accent2 : C.accent1));
const ent = (t) => ({ text: t, options: { bold: true, color: H.lt1, fill: { color: H.dk2 } } });
s.addTable([
  [ent("Modalité"), ent("Source"), ent("Variables")],
  ["Optique", "Sentinel-2 SR (10 m, 5 j), masque nuages SCL", "NDVI, EVI, NDVI(t−1)"],
  ["Radar", "Sentinel-1 GRD IW (10 m, 6–12 j)", "VV, VH, VH−VV, VV/VH(t−1)"],
  ["Climat", "CHIRPS (5,5 km) + ERA5-Land (9 km)", "Pluie 12 j, cumuls 36 j / 72 j, température"],
  [{ text: "Cible", options: { bold: true } }, "NDVI observé à la période suivante (t+1)",
   "Jamais utilisée en entrée"],
], { x: 0.6, y: 3.9, w: 12.1, colW: [2.0, 5.3, 4.8], fontSize: 14, color: H.dk1,
  fontFace: "Calibri", border: { type: "solid", pt: 0.5, color: "C9D3C4" },
  fill: { color: H.lt1 }, rowH: 0.48, valign: "middle", objectName: "tableau données" });
s.addNotes("Nous avons tiré 500 points au hasard, répartis selon l'occupation du sol, et "
  + "extrait pour chacun les données de 2019 à 2024, par périodes de 12 jours : 91 000 lignes. "
  + "Le pas de 12 jours correspond au passage du satellite radar. Le Haouz est peu nuageux : "
  + "l'optique est disponible 95 % du temps. La cible est le NDVI de la période suivante.");

// ================================================================ 4. Méthode
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Données et méthode" });
s.addText("Méthode : un protocole de comparaison rigoureux", { placeholder: "title" });
const etapes = ["Extraction\nGEE", "Préparation\n& masques", "Modèle de\nréférence",
  "Scénarios\nd'absence", "Stratégies de\nrobustesse"];
etapes.forEach((t, i) => {
  const x = 0.75 + i * 2.5;
  pastille(s, x + 0.65, 1.6, String(i + 1), i < 3 ? C.accent1 : C.accent2, 0.7);
  s.addText(t, { x, y: 2.4, w: 2.0, h: 0.8, align: "center", fontSize: 15, bold: true,
    color: C.text1, margin: 0, isTextBox: true });
  if (i < 4) s.addShape(pres.shapes.LINE, { x: x + 1.5, y: 1.95, w: 1.3, h: 0,
    line: { color: C.accent6, width: 1.5, endArrowType: "triangle" }, objectName: "flèche" });
});
const blocs = [
  ["Tâche", "Prédire le NDVI à t+1 à partir des données à t.\nFusion précoce : 16 variables "
   + "concaténées → régression linéaire, Random Forest, MLP."],
  ["Découpage strict", "Temps : train 2019–2022, validation 2023, test 2024.\nEspace : blocs "
   + "de ~5 km réservés au test → aucun voisin vu à l'entraînement."],
  ["Comparaison équitable", "Même jeu de test pour tous les scénarios ; la cible n'est jamais "
   + "supprimée ; 5 tirages pour les absences aléatoires."],
];
blocs.forEach(([t, d], i) => {
  const x = 0.6 + i * 4.1;
  carte(s, x, 3.55, 3.85, 3.0, "carte " + t);
  s.addText([{ text: t, options: { bold: true, fontSize: 17, breakLine: true,
    paraSpaceAfter: 6 } }, { text: d, options: { fontSize: 14 } }],
    { x: x + 0.25, y: 3.75, w: 3.35, h: 2.6, color: C.text1, valign: "top", margin: 0,
      isTextBox: true });
});
s.addNotes("La démarche suit cinq étapes. Le point le plus important est la rigueur du "
  + "protocole : on entraîne sur 2019 à 2022 et on teste sur 2024, sur des zones "
  + "géographiques jamais vues. Tous les scénarios sont évalués sur exactement le même jeu "
  + "de test, pour que les comparaisons soient justes.");

// ================================================================ 5. Référence
pres.addSection({ title: "Résultats" });
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
s.addText("Référence : le Random Forest atteint R² = 0,94", { placeholder: "title" });
const ordre = [["RF", "Random Forest"], ["HGB", "HistGradBoost"], ["linéaire", "Linéaire"],
  ["MLP", "MLP"], ["persistance", "Persistance"], ["climatologie", "Climatologie"]];
s.addChart(pres.charts.BAR, [{ name: "RMSE (test)", labels: ordre.map((o) => o[1]),
  values: ordre.map((o) => R.ref[o[0]].RMSE) }], {
  x: 0.6, y: 1.5, w: 7.4, h: 5.2, barDir: "bar", catAxisOrientation: "maxMin",
  chartColors: [H.accent1, H.accent1, H.accent1, H.accent1, H.accent2, H.accent4],
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
  valAxisLabelFormatCode: "0.00", showLegend: false, showTitle: true,
  title: "Erreur RMSE sur le test 2024 (plus bas = meilleur)", titleFontSize: 14,
  titleColor: H.dk1, ...axes, objectName: "graphique référence" });
stat(s, 8.5, 1.6, 4.2, "R² = " + fr(R.ref.RF.R2, 2), "Random Forest, données complètes");
stat(s, 8.5, 3.3, 4.2, "R² = " + fr(R.ref.persistance.R2, 2),
  "Persistance : « NDVI demain = NDVI aujourd'hui »", C.accent2);
s.addText("Le NDVI change peu en 12 jours : le NDVI actuel est déjà le meilleur indice.",
  { x: 8.5, y: 5.1, w: 4.2, h: 1.2, fontSize: 15, italic: true, color: C.text2, margin: 0,
    isTextBox: true });
s.addNotes("Avec toutes les données, le Random Forest est le meilleur, avec un R² de 0,94. "
  + "Mais attention : la règle naïve « le NDVI de demain est celui d'aujourd'hui » fait déjà "
  + "0,93. C'est l'autocorrélation temporelle : la végétation change lentement. Cela annonce "
  + "la suite : l'information la plus précieuse est le NDVI actuel, donc l'optique.");

// ================================================================ 6. Scénarios
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
s.addText("Trois types d'absence, simulés sur le même test", { placeholder: "title" });
const typ = (t, col) => ({ text: t, options: { bold: true, color: col } });
s.addTable([
  [ent("Code"), ent("Type d'absence"), ent("Ce qui est retiré"), ent("Situation réelle")],
  ["A", typ("aucune", H.accent1), "Rien (référence)", "Cas idéal"],
  ["B80 → B20", typ("observations", H.accent2), "20 % à 80 % des images optiques",
   "Jours nuageux"],
  ["R80 → R20", typ("observations", H.accent2), "20 % à 80 % des acquisitions radar",
   "Passages manqués"],
  ["C / D / E", typ("modalité", H.accent4), "Toute l'optique / le radar / le climat",
   "Longue période nuageuse, panne"],
  ["F1 / F2 / F3", typ("2 modalités", H.accent4), "Deux sources en même temps", "Pire cas"],
  ["V1 / V2", typ("variable", H.accent5), "L'EVI / la polarisation VH",
   "Indice non calculé, radar VV seul"],
], { x: 0.6, y: 1.55, w: 12.1, colW: [1.9, 2.4, 4.4, 3.4], fontSize: 15, color: H.dk1,
  border: { type: "solid", pt: 0.5, color: "C9D3C4" }, fill: { color: H.lt1 }, rowH: 0.52,
  valign: "middle", objectName: "tableau scénarios" });
carte(s, 0.6, 5.5, 12.1, 1.1, "carte précision");
s.addText("On supprime des images entières (point, date) : une image manquante efface les "
  + "variables de la période t et la variable retardée de la période suivante.",
  { x: 0.85, y: 5.6, w: 11.6, h: 0.9, fontSize: 15, color: C.text1, valign: "middle",
    margin: 0, isTextBox: true });
s.addNotes("Le sujet demande de distinguer trois types d'absence, qui ne sont pas "
  + "équivalents : retirer une variable, perdre une partie des observations, ou perdre "
  + "toute une modalité. Les modèles sont entraînés sur des données complètes, et on dégrade "
  + "seulement le jeu de test, toujours le même.");

// ================================================================ 7. Modalités
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
s.addText("Sans optique, le modèle ne prédit plus rien", { placeholder: "title" });
const sc7 = [["A", "Complet"], ["D", "Sans radar"], ["E", "Sans climat"],
  ["F3", "Sans radar ni climat"], ["C", "Sans optique"], ["F2", "Sans optique ni climat"],
  ["F1", "Sans optique ni radar"]];
s.addChart(pres.charts.BAR, [{ name: "RMSE", labels: sc7.map((x) => x[1]),
  values: sc7.map((x) => R.ax4[x[0]].RMSE) }], {
  x: 0.6, y: 1.5, w: 7.6, h: 5.2, barDir: "bar", catAxisOrientation: "maxMin",
  chartColors: [H.accent1, H.accent3, H.accent3, H.accent3, H.accent4, H.accent4, H.accent4],
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
  valAxisLabelFormatCode: "0.00", showLegend: false, showTitle: true,
  title: "RMSE du Random Forest selon la modalité absente", titleFontSize: 14,
  titleColor: H.dk1, ...axes, objectName: "graphique modalités" });
stat(s, 8.7, 1.6, 4.0, "× 4", "erreur sans optique (" + pct(R.ax4.C.degr) + "), R² ≈ "
  + fr(R.ax4.C.R2, 2), C.accent4);
stat(s, 8.7, 3.25, 4.0, "< 5 %", "de dégradation sans radar ou sans climat", C.accent3);
s.addText("Même un modèle réentraîné sans optique reste mauvais (RMSE "
  + fr(R.spe.C) + ") : le radar et la pluie ne remplacent pas l'optique.",
  { x: 8.7, y: 5.0, w: 4.0, h: 1.5, fontSize: 15, italic: true, color: C.text2, margin: 0,
    isTextBox: true });
s.addNotes("Résultat principal : sans l'optique, l'erreur est multipliée par quatre et le R² "
  + "tombe à zéro. Sans radar ou sans climat, presque rien ne change. Et même un modèle "
  + "entraîné exprès sans optique reste mauvais : pour prédire le NDVI à 12 jours, rien ne "
  + "remplace le NDVI actuel. La pluie agit avec un retard de plusieurs semaines.");

// ================================================================ 8. Observations
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
s.addText("20 % d'images en moins suffisent à doubler l'erreur", { placeholder: "title" });
const niv = [["A", "100 %"], ["B80", "80 %"], ["B60", "60 %"], ["B40", "40 %"], ["B20", "20 %"]];
s.addChart(pres.charts.LINE, [{ name: "Random Forest", labels: niv.map((x) => x[1]),
  values: niv.map((x) => R.ax4[x[0]].RMSE) }], {
  x: 0.6, y: 1.5, w: 7.2, h: 5.2, chartColors: [H.accent4], lineSize: 3,
  lineDataSymbol: "circle", lineDataSymbolSize: 9, showValue: true,
  dataLabelPosition: "t", dataLabelFormatCode: "0.000", valAxisLabelFormatCode: "0.00",
  showLegend: false, showTitle: true, showCatAxisTitle: true,
  catAxisTitle: "Images optiques disponibles", catAxisTitleFontSize: 12,
  catAxisTitleColor: H.dk1, title: "RMSE selon la part d'images optiques (moy. 5 tirages)",
  titleFontSize: 14, titleColor: H.dk1, ...axes, objectName: "graphique observations" });
const ins = [
  [pct(R.ax4.B80.degr), "d'erreur avec 80 % des images optiques", C.accent4],
  [pct(R.ax4.R20.degr), "d'erreur avec seulement 20 % du radar", C.accent3],
  [pct(R.ax4.V1.degr), "en retirant juste l'EVI… mais 0 % si le modèle est réentraîné sans",
   C.accent5],
];
ins.forEach(([v, l, col], i) => {
  const y = 1.55 + i * 1.75;
  carte(s, 8.3, y, 4.4, 1.55, "carte " + i);
  s.addText(v, { x: 8.5, y: y + 0.1, w: 1.6, h: 1.35, fontSize: 28, bold: true, color: col,
    fontFace: THEME.headFontFace, valign: "middle", margin: 0, isTextBox: true });
  s.addText(l, { x: 10.15, y: y + 0.1, w: 2.4, h: 1.35, fontSize: 14, color: C.text1,
    valign: "middle", margin: 0, isTextBox: true });
});
s.addNotes("Perdre seulement 20 % des images optiques double déjà l'erreur : le modèle remplace "
  + "la valeur manquante par la moyenne et croit qu'un champ vert est sec. Perdre 80 % du "
  + "radar ne change rien. Cas étonnant : retirer seulement l'EVI augmente l'erreur de 49 %, "
  + "alors qu'un modèle réentraîné sans EVI ne perd rien. Le problème n'est pas l'information "
  + "perdue, c'est que le modèle n'a pas appris à s'en passer.");

// ================================================================ 9. Robustesse
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
s.addText("Entraîner avec des absences rend le modèle robuste", { placeholder: "title" });
const strat = [["RF complet", "Entraîné complet", H.accent4],
  ["RF augmenté", "Augmenté", H.accent1], ["RF augmenté+masques", "Augmenté + masques", H.accent2]];
s.addChart(pres.charts.LINE, strat.map(([k, n]) => ({ name: n, labels: niv.map((x) => x[1]),
  values: niv.map((x) => R.ax5[x[0]][k]) })), {
  x: 0.6, y: 1.5, w: 7.2, h: 5.2, chartColors: strat.map((x) => x[2]), lineSize: 3,
  lineDataSymbol: "circle", lineDataSymbolSize: 8, valAxisLabelFormatCode: "0.00",
  showLegend: true, legendPos: "b", showTitle: true, showCatAxisTitle: true,
  catAxisTitle: "Images optiques disponibles", catAxisTitleFontSize: 12,
  catAxisTitleColor: H.dk1, title: "RMSE du Random Forest selon la stratégie",
  titleFontSize: 14, titleColor: H.dk1, ...axes, objectName: "graphique robustesse" });
const gains = [
  ["80 % d'optique", R.ax5.B80["RF complet"], R.ax5.B80["RF augmenté"]],
  ["Sans optique", R.ax5.C["RF complet"], R.ax5.C["RF augmenté"]],
  ["Tout disponible", R.ax5.A["RF complet"], R.ax5.A["RF augmenté"]],
];
gains.forEach(([t, a, b], i) => {
  const y = 1.55 + i * 1.2;
  carte(s, 8.3, y, 4.4, 1.05, "carte gain " + i);
  s.addText([{ text: t, options: { bold: true, fontSize: 15, breakLine: true } },
    { text: "RMSE " + fr(a) + " → " + fr(b), options: { fontSize: 15 } }],
    { x: 8.5, y: y + 0.08, w: 4.0, h: 0.9, color: C.text1, valign: "middle", margin: 0,
      isTextBox: true });
});
s.addText("Sans optique, le modèle augmenté égale le modèle spécialisé (" + fr(R.spe.C)
  + "). Les masques n'ajoutent qu'un gain marginal.",
  { x: 8.3, y: 5.25, w: 4.4, h: 1.3, fontSize: 15, italic: true, color: C.text2, margin: 0,
    isTextBox: true });
s.addNotes("La solution : pendant l'entraînement, on cache volontairement des données au "
  + "modèle. Résultat : avec 80 % des images optiques, l'erreur passe de 0,058 à 0,038 ; sans "
  + "optique, de 0,118 à 0,098, autant qu'un modèle spécialisé. Le coût quand tout est "
  + "disponible est minuscule. Les masques de disponibilité, eux, n'apportent presque rien "
  + "de plus : c'est l'entraînement avec absences qui fait la différence.");

// ================================================================ 10. Discussion
pres.addSection({ title: "Conclusion" });
s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conclusion" });
s.addText("Réponses aux questions et limites", { placeholder: "title" });
const rep = [
  ["Modalité la plus utile ?", "L'optique, de loin (autocorrélation du NDVI)"],
  ["Absence partielle ≠ totale ?", "Oui : 3 types d'effets très différents"],
  ["Modèles sensibles ?", "Oui, linéaire, RF et MLP de façon comparable"],
  ["Masques utiles ?", "Peu ; l'augmentation fait l'essentiel"],
  ["Un modèle pour tout ?", "Oui, s'il est entraîné avec des absences"],
];
rep.forEach(([q, a], i) => {
  const y = 1.55 + i * 1.0;
  pastille(s, 0.6, y + 0.12, "Q" + (i + 1), C.accent1, 0.62);
  s.addText([{ text: q, options: { bold: true, fontSize: 15, breakLine: true } },
    { text: a, options: { fontSize: 14 } }],
    { x: 1.4, y, w: 5.6, h: 0.88, color: C.text1, valign: "middle", margin: 0,
      isTextBox: true });
});
carte(s, 7.5, 1.55, 5.2, 4.95, "carte limites");
s.addText([
  { text: "Limites", options: { bold: true, fontSize: 18, breakLine: true,
    fontFace: THEME.headFontFace, paraSpaceAfter: 6 } },
  { text: "Une seule zone, peu nuageuse, horizon de 12 jours", options: { bullet: true,
    breakLine: true } },
  { text: "Absences simulées indépendantes (nuages réels corrélés)", options: { bullet: true,
    breakLine: true } },
  { text: "Radar simplifié : orbites mélangées, pas de filtrage", options: { bullet: true,
    breakLine: true } },
  { text: "Imputation par la moyenne seulement", options: { bullet: true, breakLine: true } },
  { text: "Cibles nuageuses écartées (biais)", options: { bullet: true } },
], { x: 7.75, y: 1.75, w: 4.75, h: 4.6, fontSize: 15, color: C.text1, valign: "top",
  margin: 0, paraSpaceAfter: 8, isTextBox: true });
s.addNotes("Pour résumer nos réponses : l'optique est la modalité clé ; les trois types "
  + "d'absence ont des effets différents ; tous les modèles sont sensibles ; les masques "
  + "aident peu ; et un seul modèle peut gérer toutes les combinaisons s'il a vu des absences "
  + "pendant l'entraînement. Nos limites : une seule zone peu nuageuse, des absences simulées "
  + "indépendantes, un traitement radar simple et une imputation basique.");

// ================================================================ 11. Conclusion
s = pres.addSlide({ masterName: "FIN", sectionTitle: "Conclusion" });
s.addText("Conclusion et perspectives", { placeholder: "title" });
const concl = [
  ["1", "L'optique est critique : sans elle, l'erreur est multipliée par 4"],
  ["2", "Le type d'absence compte autant que la quantité de données perdues"],
  ["3", "Entraîner avec des absences simulées : un seul modèle robuste, coût négligeable"],
];
concl.forEach(([n, t], i) => {
  const y = 1.65 + i * 1.05;
  pastille(s, 0.6, y, n, C.accent2, 0.7);
  s.addText(t, { x: 1.55, y, w: 11.0, h: 0.7, fontSize: 19, color: C.background1,
    valign: "middle", margin: 0, isTextBox: true });
});
s.addText([
  { text: "Perspectives : ", options: { bold: true } },
  { text: "imputation par interpolation ou à partir du radar, nuages simulés de façon "
    + "réaliste, radar mieux traité, horizons plus longs, autres régions du Maroc." },
], { x: 0.6, y: 5.0, w: 12.1, h: 0.9, fontSize: 16, color: C.background2, margin: 0,
  isTextBox: true });
s.addText("Merci — questions ?", { x: 0.6, y: 6.15, w: 12.1, h: 0.7, fontSize: 26,
  bold: true, color: C.background1, fontFace: THEME.headFontFace, margin: 0,
  isTextBox: true });
s.addNotes("Trois messages à retenir. Un : l'optique est indispensable pour cette tâche. "
  + "Deux : il faut distinguer les types d'absence. Trois : une stratégie très simple, "
  + "entraîner avec des absences simulées, rend le modèle robuste à moindre coût. Merci de "
  + "votre attention, nous sommes prêts pour vos questions.");

// ---------------------------------------------------------------- écriture
(async () => {
  await pres.writeFile({ fileName: SORTIE });
  await applyTheme(SORTIE, THEME);
  console.log("Présentation écrite :", SORTIE);
})();
