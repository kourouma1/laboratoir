#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CONTRÔLE AVANT DÉCOLLAGE : tout ce qui peut mal tourner le jour J, vérifié en une commande.

  python3 outils/prevol.py            # le matin, puis après chaque gros changement
  python3 outils/prevol.py --rapide   # sans compiler ni tester le bot

Chaque ligne : ✓ OK, ! À SURVEILLER, ✕ À CORRIGER (avec quoi faire).
"""
import argparse
import datetime
import email.utils
import glob
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cg  # noqa: E402

RACINE = cg.RACINE
OK, ATTENTION, ECHEC = "ok", "attention", "echec"
ICONE = {OK: "✓", ATTENTION: "!", ECHEC: "✕"}
RESULTATS = []


def noter(niveau, titre, detail="", conseil=""):
    RESULTATS.append((niveau, titre, detail, conseil))
    ligne = f"  {ICONE[niveau]} {titre:<26} {detail}"
    print(ligne)
    if conseil and niveau != OK:
        print(f"      -> {conseil}")


def heure_locale(iso):
    t = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return t.astimezone().strftime("%H:%M")


def verifier_horloge():
    import urllib.error
    try:
        try:
            entetes = urllib.request.urlopen(cg.BASE + "/limits", timeout=10).headers
        except urllib.error.HTTPError as e:   # 401 sans jeton : la réponse porte quand même l'heure
            entetes = e.headers
        serveur = email.utils.parsedate_to_datetime(entetes["Date"])
    except Exception as e:
        noter(ATTENTION, "Horloge", f"impossible de comparer avec le serveur ({type(e).__name__})")
        return
    ecart = (datetime.datetime.now(datetime.timezone.utc) - serveur).total_seconds()
    decalage = datetime.datetime.now().astimezone().strftime("%z")
    if abs(ecart) > 5:
        noter(ATTENTION, "Horloge", f"décalée de {ecart:+.0f} s par rapport à CodinGame",
              "sudo timedatectl set-ntp true")
    else:
        noter(OK, "Horloge", f"à l'heure (écart {ecart:+.0f} s), fuseau UTC{decalage[:3]}:{decalage[3:]}")


def verifier_outils():
    gpp = shutil.which("g++")
    if not gpp:
        noter(ECHEC, "Compilateur C++", "g++ introuvable", "sudo apt install g++")
    else:
        v = subprocess.run([gpp, "-dumpfullversion"], capture_output=True, text=True).stdout.strip()
        noter(OK, "Compilateur C++", f"g++ {v}")
    v = sys.version_info
    niveau = OK if v >= (3, 10) else ECHEC
    noter(niveau, "Python", f"{v.major}.{v.minor}.{v.micro}", "Python 3.10 ou plus requis")


def verifier_api():
    debut = time.perf_counter()
    try:
        moi = cg.requete("GET", "/me")
    except Exception as e:
        noter(ECHEC, "Connexion API", str(e)[:90],
              "réseau ? sinon : python3 outils/cg.py connexion (jeton expiré)")
        return None
    ms = (time.perf_counter() - debut) * 1000
    niveau = OK if ms < 1500 else ATTENTION
    noter(niveau, "Connexion API", f"{moi.get('nickname')} ({ms:.0f} ms)",
          "réseau lent : préparer le partage de connexion du téléphone")
    return moi


def verifier_competition():
    c = cg.charger_cible()
    if c.get("type") != "challenges":
        noter(ECHEC, "Cible", f"{c.get('type')}/{c.get('id')}",
              "outils/cible.json doit viser la compétition (type challenges)")
        return None
    try:
        r = cg.requete("GET", cg.chemin_cible())
    except Exception as e:
        noter(ECHEC, "Compétition", str(e)[:90])
        return None
    if r.get("registered") is False:
        noter(ECHEC, "Inscription", "équipe NON inscrite", "python3 outils/cg.py inscription")
    else:
        noter(OK, "Inscription", f"{r.get('title')} : inscrit")
    statut, debut, fin = r.get("status"), r.get("start"), r.get("end")
    horaire = f"{heure_locale(debut)} -> {heure_locale(fin)} (heure de cette machine)" if debut and fin else ""
    if statut == "upcoming":
        h = (r.get("starts_in_seconds") or 0) / 3600
        noter(OK, "Ouverture", f"dans {h:.1f} h, {horaire}")
    elif statut in ("active", "running", "started", "ongoing"):
        noter(OK, "Compétition", f"EN COURS, {horaire}")
    else:
        noter(ATTENTION, "Compétition", f"statut « {statut} », {horaire}")
    return r


def verifier_equipe():
    try:
        s = cg.requete("GET", cg.chemin_cible() + "/squads").get("my_squad") or {}
    except Exception as e:
        noter(ATTENTION, "Équipe", f"illisible ({str(e)[:60]})")
        return
    if not s:
        noter(ECHEC, "Équipe", "aucune équipe", "créer ou rejoindre l'équipe sur le site")
        return
    membres = ", ".join(s.get("members") or [])
    noter(OK, "Équipe", f"{s.get('name')} : {s.get('member_count')} membres ({membres})")


def verifier_limites(competition):
    jeu = cg.charger_jeu()
    lt, lp = jeu.get("limite_tour_ms"), jeu.get("limite_premier_tour_ms")
    ouverte = competition and competition.get("status") not in ("upcoming", None)
    if lt and lp:
        noter(OK, "Limites de temps (jeu.json)", f"{lt:g} ms par tour, {lp:g} ms au 1er tour")
        # Le budget du bot doit être la moitié
        try:
            with open(os.path.join(RACINE, "bot.cpp"), encoding="utf-8") as f:
                code = f.read()
            import re
            m = re.search(r"TEMPS_TOUR_MS\s*=\s*([\d.]+)", code)
            p = re.search(r"TEMPS_PREMIER_TOUR_MS\s*=\s*([\d.]+)", code)
            if m and float(m.group(1)) > lt * 0.55:
                noter(ECHEC, "Budget du bot", f"TEMPS_TOUR_MS = {m.group(1)} pour une limite de {lt:g} ms",
                      f"mettre TEMPS_TOUR_MS = {lt / 2:g} dans bot.cpp (50 % de la limite)")
            elif m:
                noter(OK, "Budget du bot", f"TEMPS_TOUR_MS = {m.group(1)} ms ({100 * float(m.group(1)) / lt:.0f} % de la limite)")
            if p and float(p.group(1)) > lp * 0.55:
                noter(ECHEC, "Budget 1er tour", f"TEMPS_PREMIER_TOUR_MS = {p.group(1)} pour {lp:g} ms",
                      f"mettre TEMPS_PREMIER_TOUR_MS = {lp / 2:g} dans bot.cpp")
        except OSError:
            pass
    elif ouverte:
        noter(ECHEC, "Limites de temps (jeu.json)", "non fixées",
              "python3 outils/jour_j.py --limites <ms par tour> <ms 1er tour>  (lues dans l'énoncé)")
    else:
        noter(OK, "Limites de temps (jeu.json)", "seront fixées à l'ouverture par outils/jour_j.py")


def verifier_bot():
    r = subprocess.run([sys.executable, os.path.join(RACINE, "outils", "tester.py")],
                       capture_output=True, text=True, timeout=600)
    if "TOUT EST OK" in r.stdout:
        tours = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("OK")]
        noter(OK, "bot.cpp (tester.py)", f"compile, {len(tours)} partie(s) de test sans erreur")
    else:
        derniere = [l.strip() for l in (r.stdout + r.stderr).splitlines() if "ECHEC" in l][:1]
        noter(ECHEC, "bot.cpp (tester.py)", derniere[0][:90] if derniere else "échec",
              "python3 outils/tester.py   (lire le détail)")


def verifier_arbitre():
    chemin = os.path.join(RACINE, "arbitre.py")
    if not os.path.exists(chemin):
        noter(ATTENTION, "Arène locale", "arbitre.py absent", "cp modeles/arbitre_modele.py arbitre.py")
        return
    try:
        import arene  # noqa: F401  (fournit ArbitreBase)
        spec = importlib.util.spec_from_file_location("arbitre_prevol", chemin)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        a = m.Arbitre(m.Arbitre.JOUEURS[0], random.Random(1))
        a.entree_initiale(0)
        a.entree_tour(0)
        noter(OK, "Arène locale", "arbitre.py rempli (vérifier : arene.py bot.cpp bot.cpp -n 4)")
    except NotImplementedError as e:
        noter(ATTENTION, "Arène locale", f"arbitre.py à remplir (« {e} »)",
              "le jour J, entre 0h45 et 1h30 (voir PLAYBOOK, Arène locale)")
    except Exception as e:
        noter(ECHEC, "Arène locale", f"arbitre.py plante : {type(e).__name__}: {str(e)[:60]}",
              "python3 outils/arene.py bot.cpp bot.cpp -n 1")


def verifier_git():
    def git(*a):
        return subprocess.run(["git", "-C", RACINE, *a], capture_output=True, text=True)
    branche = git("branch", "--show-current").stdout.strip()
    sales = [l for l in git("status", "--porcelain").stdout.splitlines() if l.strip()]
    git("fetch", "--quiet")
    compte = git("rev-list", "--left-right", "--count", "HEAD...@{upstream}").stdout.split()
    detail = f"branche {branche}"
    niveau, conseil = OK, ""
    if sales:
        detail += f", {len(sales)} fichier(s) modifié(s) non archivés"
        niveau, conseil = ATTENTION, "python3 outils/sauver.py \"message\" (ou git status)"
    if len(compte) == 2:
        avance, retard = map(int, compte)
        if retard:
            detail += f", {retard} commit(s) à récupérer"
            niveau, conseil = ATTENTION, "git pull --rebase"
        if avance:
            detail += f", {avance} commit(s) non poussés"
    noter(niveau, "Git", detail, conseil)


def verifier_tableau():
    r = subprocess.run(["pgrep", "-af", "tableau.py"], capture_output=True, text=True)
    lignes = [l for l in r.stdout.splitlines() if "--suivre" in l]
    if not lignes:
        noter(ATTENTION, "Tableau de bord", "pas de suivi en cours",
              "python3 outils/tableau.py --suivre 60  (outils/jour_j.py le lance tout seul)")
    elif any("--puzzle" in l for l in lignes):
        noter(ATTENTION, "Tableau de bord", "suit un jeu d'ENTRAÎNEMENT",
              "arrêter ce suivi et lancer : python3 outils/tableau.py --suivre 60")
    else:
        noter(OK, "Tableau de bord", "suivi de la compétition en cours")


def verifier_machine():
    libre = shutil.disk_usage(RACINE).free / 1e9
    noter(OK if libre > 2 else ATTENTION, "Disque", f"{libre:.0f} Go libres", "libérer de la place")
    secteur = None
    for d in glob.glob("/sys/class/power_supply/*"):
        try:
            with open(os.path.join(d, "type")) as f:
                if f.read().strip() != "Mains":
                    continue
            with open(os.path.join(d, "online")) as f:
                secteur = secteur or f.read().strip() == "1"
        except OSError:
            pass
    if secteur is False:
        noter(ATTENTION, "Alimentation", "sur batterie", "brancher le chargeur pour toute la journée")
    elif secteur:
        noter(OK, "Alimentation", "sur secteur")


def main():
    ap = argparse.ArgumentParser(description="Contrôle complet avant l'épreuve")
    ap.add_argument("--rapide", action="store_true", help="sans compiler ni tester bot.cpp")
    args = ap.parse_args()
    print("\n  CONTRÔLE AVANT DÉCOLLAGE\n")
    verifier_horloge()
    verifier_outils()
    if verifier_api():
        competition = verifier_competition()
        verifier_equipe()
    else:
        competition = None
    verifier_limites(competition)
    if not args.rapide:
        verifier_bot()
    verifier_arbitre()
    verifier_git()
    verifier_tableau()
    verifier_machine()

    echecs = sum(1 for r in RESULTATS if r[0] == ECHEC)
    attentions = sum(1 for r in RESULTATS if r[0] == ATTENTION)
    print()
    if echecs:
        print(f"  ✕ {echecs} point(s) À CORRIGER avant de continuer, {attentions} à surveiller.")
    elif attentions:
        print(f"  ! Prêt, avec {attentions} point(s) à surveiller.")
    else:
        print("  ✓ TOUT EST PRÊT.")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
