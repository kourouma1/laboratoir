#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Met à jour le tableau de bord (tableau/index.html).

  python3 outils/tableau.py                         # une mise à jour (cible de cible.json)
  python3 outils/tableau.py --puzzle tron-battle    # pour un puzzle d'entraînement
  python3 outils/tableau.py --suivre 60             # mise à jour toutes les 60 s (laisser tourner)

Puis ouvrir tableau/index.html dans le navigateur (double-clic). La page se recharge
toute seule si « Actualisation auto » est cochée.

Ce script lit l'API CodinGame avec VOTRE jeton (il reste sur votre machine : rien n'est
mis en ligne) et les historiques de donnees/ (progres, comparaisons, tests).
"""
import argparse
import datetime
import difflib
import glob
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cg  # noqa: E402

RACINE = cg.RACINE
SORTIE = os.path.join(RACINE, "tableau", "donnees.js")


def lire_jsonl(nom):
    chemin = os.path.join(cg.DOSSIER_DONNEES, nom + ".jsonl")
    lignes = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                l = l.strip()
                if l:
                    try:
                        lignes.append(json.loads(l))
                    except ValueError:
                        pass
    return lignes


def lire_journal_versions(dossier=RACINE):
    chemin = os.path.join(dossier, "versions", "JOURNAL.md")
    versions = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                cases = [c.strip() for c in l.strip().strip("|").split("|")]
                if len(cases) == 4 and cases[0].startswith("v") and cases[0].endswith(".cpp"):
                    versions.append({"version": cases[0], "heure": cases[1], "marques": cases[2], "note": cases[3]})
    return versions


# ====================== Fiches qualité des versions ======================
MOTIF_REGLAGE = re.compile(r"^\s*(?:static\s+)?constexpr\s+[\w:<>]+\s+([A-Z][A-Z0-9_]*)\s*=\s*([^;]+);", re.M)
MOTIF_SOUMISSION = re.compile(r"soumission (\d+)")
ORDRE_LIGUES = ["wood3", "wood2", "wood1", "bronze", "silver", "gold", "legend"]


def empreinte_texte(texte):
    """Même calcul que tester.py et cg.py comparer : même code = même empreinte."""
    return hashlib.sha1(texte.encode()).hexdigest()[:12]


def dossiers_jeux():
    """{nom du jeu : dossier} : « competition » (racine) puis chaque entrainement/<jeu>/."""
    jeux = {"competition": RACINE}
    for d in sorted(glob.glob(os.path.join(RACINE, "entrainement", "*", "versions"))):
        jeux[os.path.basename(os.path.dirname(d))] = os.path.dirname(d)
    return jeux


def jeu_de_la_cible(cible, jeux):
    genre, _, ident = (cible or "").partition("/")
    if genre == "puzzles":
        for nom in jeux:
            if nom != "competition" and (ident == nom or ident.startswith(nom)):
                return nom
    return "competition"


def resume_test(t):
    f = t.get("fichiers") or []
    val = lambda cle: [x[cle] for x in f if x.get(cle) is not None]
    moy = lambda l: round(sum(l) / len(l), 1) if l else None
    return {"date": t.get("date"), "ok": t.get("ok"), "limite_ms": t.get("limite_ms"),
            "avertissements": t.get("avertissements"), "parties": len(f),
            "tours": sum(x.get("tours") or 0 for x in f),
            "pire_ms": max(val("pire_ms"), default=None), "moy_ms": moy(val("moy_ms")),
            "profondeur_min": min(val("profondeur_min"), default=None),
            "profondeur_moy": moy(val("profondeur_moy")),
            "echecs": [x.get("fichier") for x in f if not x.get("ok")]}


def fiches_jeu(dossier, tests, comparaisons, historique):
    vdir = os.path.join(dossier, "versions")
    journal = {v["version"]: v for v in lire_journal_versions(dossier)}
    emp_meilleure = None
    if os.path.exists(os.path.join(vdir, "MEILLEURE.cpp")):
        with open(os.path.join(vdir, "MEILLEURE.cpp"), encoding="utf-8") as f:
            emp_meilleure = empreinte_texte(f.read())
    emp_bot = None
    if os.path.exists(os.path.join(dossier, "bot.cpp")):
        with open(os.path.join(dossier, "bot.cpp"), encoding="utf-8") as f:
            emp_bot = empreinte_texte(f.read())

    def numero(chemin):
        m = re.match(r"v(\d+)", os.path.basename(chemin))
        return int(m.group(1)) if m else 0

    fichiers = [f for f in glob.glob(os.path.join(vdir, "*.cpp")) if os.path.basename(f) != "MEILLEURE.cpp"]
    fichiers.sort(key=lambda f: (numero(f), os.path.getmtime(f), f))

    # Une fiche par code distinct (deux copies identiques = une seule version,
    # nommée d'après la copie la plus récente, ex. v004 = v003 resoumise).
    fiches, par_emp = [], {}
    for chemin in fichiers:
        with open(chemin, encoding="utf-8") as f:
            texte = f.read()
        emp = empreinte_texte(texte)
        nom, rel = os.path.basename(chemin), os.path.relpath(chemin, RACINE)
        if emp in par_emp:
            fiche = par_emp[emp]
            fiche["aussi"].append(fiche["nom"])
            fiche["nom"] = nom
            fiche["chemins"].append(rel)
            fiche["_numero"] = numero(chemin)
        else:
            reglages = {}
            for k, v in MOTIF_REGLAGE.findall(texte):
                reglages.setdefault(k, v.split(",")[0].strip())
            fiche = {"_numero": numero(chemin), "nom": nom, "aussi": [], "chemins": [rel], "empreinte": emp,
                     "lignes": sum(1 for l in texte.splitlines() if l.strip()),
                     "reglages": reglages, "_texte": texte, "notes": [], "marques": [],
                     "meilleure": emp == emp_meilleure, "bot_actuel": emp == emp_bot}
            par_emp[emp] = fiche
            fiches.append(fiche)
        j = journal.get(nom)
        if j:
            fiche["heure"] = fiche.get("heure") or j["heure"]
            fiche["notes"].append(j["note"])
            fiche["marques"] += [m for m in j["marques"].split() if m not in fiche["marques"]]

    fiches.sort(key=lambda f: f["_numero"])
    for i, fiche in enumerate(fiches):
        emp, chemins = fiche["empreinte"], set(fiche["chemins"])
        # Changements depuis la version précédente
        if i:
            prec = fiches[i - 1]
            plus = moins = 0
            for l in difflib.unified_diff(prec["_texte"].splitlines(), fiche["_texte"].splitlines(), lineterm="", n=0):
                if l.startswith("+") and not l.startswith("+++"):
                    plus += 1
                elif l.startswith("-") and not l.startswith("---"):
                    moins += 1
            fiche["depuis"] = {"version": prec["nom"], "ajouts": plus, "retraits": moins,
                               "reglages": [{"nom": k, "avant": prec["reglages"].get(k), "apres": fiche["reglages"].get(k)}
                                            for k in sorted(set(prec["reglages"]) | set(fiche["reglages"]))
                                            if prec["reglages"].get(k) != fiche["reglages"].get(k)]}
        # Dernier passage de tester.py sur ce code exact
        t = [x for x in tests if x.get("empreinte") == emp or x.get("source") in chemins]
        fiche["test"] = resume_test(t[-1]) if t else None
        fiche["nb_tests"] = len(t)
        # Duels (cg.py comparer) où cette version figure, de son point de vue
        duels = []
        inverse = {"meilleur": "moins_bon", "moins_bon": "meilleur", "incidents": "incidents_adversaire"}
        for c in comparaisons:
            st = c.get("stats") or {}
            if c.get("empreinte_nouveau") == emp or c.get("nouveau") in chemins:
                moi, lui, autre, gagne, perdu, verdict = st.get("A", {}), st.get("B", {}), c.get("reference"), \
                    c.get("nouveau_mieux", 0), c.get("reference_mieux", 0), c.get("verdict")
                emp_autre = c.get("empreinte_reference")
            elif c.get("empreinte_reference") == emp or c.get("reference") in chemins:
                moi, lui, autre, gagne, perdu = st.get("B", {}), st.get("A", {}), c.get("nouveau"), \
                    c.get("reference_mieux", 0), c.get("nouveau_mieux", 0)
                verdict = inverse.get(c.get("verdict"), c.get("verdict"))
                emp_autre = c.get("empreinte_nouveau")
            else:
                continue
            if (c.get("empreinte_nouveau") or 1) == (c.get("empreinte_reference") or 2):
                continue                       # une version contre elle-même (vérification d'arbitre)
            if not emp_autre and autre and os.path.exists(os.path.join(RACINE, autre)):
                with open(os.path.join(RACINE, autre), encoding="utf-8") as f:
                    emp_autre = empreinte_texte(f.read())
            pct = lambda s_: round(100 * s_["pts"] / s_["j"], 1) if s_.get("j") else None
            duels.append({"date": c.get("date"), "contre": os.path.basename(autre or "?"), "contre_empreinte": emp_autre,
                          "gagne": gagne, "perdu": perdu, "pareil": c.get("pareil", 0),
                          "points": pct(moi), "points_autre": pct(lui),
                          "incidents": moi.get("inc", 0), "parties": moi.get("j", 0),
                          "risque": c.get("risque_hasard"), "verdict": verdict})
        fiche["duels"] = duels
        # Résultat dans l'arène (soumission notée dans le journal par cg.py soumettre)
        arene = None
        for note in fiche["notes"]:
            m = MOTIF_SOUMISSION.search(note)
            if not m:
                continue
            hist = [h for h in historique if str(h.get("soumission")) == m.group(1)]
            if hist:
                fin = hist[-1]
                meilleure_ligue = max((h.get("ligue") for h in hist if h.get("ligue")),
                                      key=lambda l: ORDRE_LIGUES.index(code_ligue(l)) if code_ligue(l) in ORDRE_LIGUES else -1,
                                      default=None)
                arene = {"soumission": int(m.group(1)), "ligue": fin.get("ligue"), "score": fin.get("score"),
                         "score_boss": fin.get("score_boss"), "rang_ligue": fin.get("rang_ligue"),
                         "total_ligue": fin.get("total_ligue"), "pourcentage": fin.get("pourcentage"),
                         "meilleure_ligue": meilleure_ligue, "debut": hist[0].get("date"), "fin": fin.get("date")}
            else:
                arene = {"soumission": int(m.group(1))}
        fiche["arene"] = arene
    for fiche in fiches:
        del fiche["_texte"], fiche["_numero"]
    return fiches


def qualite(cible):
    jeux = dossiers_jeux()
    tests, comps, hist = lire_jsonl("tests"), lire_jsonl("comparaisons"), lire_jsonl("progres")
    puzzles = {}
    for h in hist:   # identifiant CodinGame de chaque jeu d'entraînement (ex. tron -> tron-battle)
        c = h.get("cible") or ""
        if c.startswith("puzzles/") and jeu_de_la_cible(c, jeux) != "competition":
            puzzles[jeu_de_la_cible(c, jeux)] = c[len("puzzles/"):]
    return {"jeu_courant": jeu_de_la_cible(cible, jeux), "puzzles": puzzles,
            "jeux": {nom: fiches_jeu(d, tests, comps, hist) for nom, d in jeux.items()}}


def code_ligue(nom):
    return re.sub(r"\s+", "", (nom or "")).lower()


def essayer(f, *args, **kw):
    try:
        return f(*args, **kw), None
    except cg.ErreurAPI as e:
        return None, str(e)
    except Exception as e:  # réseau, etc.
        return None, f"{type(e).__name__}: {e}"


def collecter():
    cible = cg.nom_cible()
    base = cg.chemin_cible()
    erreurs = {}
    donnees = {"genere_le": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
               "cible": cible}

    moi, err = essayer(cg.requete, "GET", "/me")
    donnees["pseudo"] = (moi or {}).get("nickname")
    if err:
        erreurs["me"] = err

    progres, err = essayer(cg.requete, "GET", base + "/progress")
    if progres:
        progres.pop("limits", None)
        cg.enregistrer_progres(progres)
    if err:
        erreurs["progres"] = err
    donnees["progres"] = progres

    ligue = code_ligue((progres or {}).get("league"))
    classements = {}
    if ligue:
        r, err = essayer(cg.requete, "GET", base + "/leaderboard", params={"league": ligue, "limit": 20})
        classements["ligue"] = (r or {}).get("rows", [])
        if err:
            erreurs["classement_ligue"] = err
    r, err = essayer(cg.requete, "GET", base + "/leaderboard", params={"around_me": "true", "limit": 15})
    classements["autour"] = (r or {}).get("rows", [])
    if err:
        erreurs["classement_autour"] = err
    pays = next((row.get("country") for row in classements["autour"] if row.get("me")), None)
    if pays:
        r, err = essayer(cg.requete, "GET", base + "/leaderboard", params={"country": pays, "limit": 20})
        classements["pays"] = (r or {}).get("rows", [])
        classements["code_pays"] = pays
        if err:
            erreurs["classement_pays"] = err
        if classements["pays"]:   # historique des rivaux du pays (qui monte, qui vient de soumettre)
            cg.enregistrer("pays", {"cible": cible, "pays": pays, "equipes": [
                {k: row.get(k) for k in ("nickname", "agent_id", "rank", "score", "league", "percentage", "me")}
                for row in classements["pays"]]})
    donnees["classements"] = classements

    r, err = essayer(cg.requete, "GET", base + "/battles", params={"limit": 100})
    donnees["combats"] = (r or {}).get("battles", [])
    if err:
        erreurs["combats"] = err

    donnees["historique"] = [h for h in lire_jsonl("progres") if h.get("cible") == cible]
    limite = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)
    recent = lambda h: h.get("date") and datetime.datetime.fromisoformat(h["date"]) >= limite
    donnees["rivaux_historique"] = [h for h in lire_jsonl("pays") if h.get("cible") == cible and recent(h)]
    donnees["comparaisons"] = lire_jsonl("comparaisons")
    donnees["tests"] = lire_jsonl("tests")[-30:]
    jeux = dossiers_jeux()
    donnees["versions"] = lire_journal_versions(jeux[jeu_de_la_cible(cible, jeux)])
    try:
        donnees["qualite"] = qualite(cible)
    except Exception as e:  # une fiche illisible ne doit pas bloquer le tableau
        erreurs["qualite"] = f"{type(e).__name__}: {e}"
    donnees["erreurs"] = erreurs

    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    tmp = SORTIE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("// Généré par outils/tableau.py - ne pas modifier à la main.\n")
        f.write("window.DONNEES = ")
        json.dump(donnees, f, ensure_ascii=False)
        f.write(";\n")
    os.replace(tmp, SORTIE)
    p = progres or {}
    print(f"  {datetime.datetime.now():%H:%M:%S} tableau à jour : {p.get('league')} "
          f"{p.get('league_rank')}/{p.get('league_total')}, score {p.get('score')}, "
          f"{p.get('percentage')} % des matchs" + (f"  (erreurs : {', '.join(erreurs)})" if erreurs else ""))


def main():
    ap = argparse.ArgumentParser(description="Met à jour tableau/donnees.js")
    ap.add_argument("--puzzle", help="puzzle d'entraînement (sinon : cible.json)")
    ap.add_argument("--suivre", type=int, metavar="SECONDES", help="mettre à jour en boucle")
    args = ap.parse_args()
    if args.puzzle:
        cg.CIBLE_FORCEE = {"type": "puzzles", "id": args.puzzle}
    print(f"  Cible : {cg.chemin_cible()}   page : {os.path.relpath(os.path.join(RACINE, 'tableau', 'index.html'))}")
    while True:
        collecter()
        if not args.suivre:
            break
        time.sleep(max(30, args.suivre))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Arrêté.")
