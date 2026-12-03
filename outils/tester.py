#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vérifie bot.cpp AVANT chaque soumission.

  python3 outils/tester.py                          # utilise tests/*.txt
  python3 outils/tester.py tests/mon_cas.txt        # un fichier précis
  python3 outils/tester.py --limite 50              # limite en ms par tour (défaut 50)
  python3 outils/tester.py --source entrainement/tron/bot.cpp   # un autre bot (tests/ à côté)

Deux compilations :
  1. SÉCURITÉ : AddressSanitizer + UBSan + contrôle des index des vector.
     Détecte les accès hors tableau, la mémoire mal gérée et les calculs
     invalides (comportement indéfini), avec la ligne fautive. Le temps n'est pas
     mesuré (cette version est lente).
  2. VITESSE : compilation comme sur CodinGame (le #pragma O3 du fichier s'applique).
     On vérifie qu'aucun tour ne dépasse la limite de temps.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(RACINE, "bot.cpp")
BUILD = os.path.join(RACINE, "build")
EXE_SECU = os.path.join(BUILD, "bot_securite")
EXE_VITE = os.path.join(BUILD, "bot_vitesse")
RESULTATS = []   # détail par fichier, enregistré dans donnees/tests.jsonl
MOTIF_TOUR = re.compile(r"^\[T(\d+)\] ([\d.eE+-]+) ms")

COMMUN = ["-std=gnu++17", "-Wall", "-Wextra", "-Wshadow"]
FLAGS_SECU = COMMUN + ["-O1", "-g", "-fno-omit-frame-pointer",
                       "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                       "-D_GLIBCXX_ASSERTIONS", "-DLOCAL"]
FLAGS_VITE = COMMUN + ["-DLOCAL"]          # pas de -O : le #pragma du fichier fait le travail
SIGNES_PLANTAGE = ("AddressSanitizer", "runtime error:", "EXCEPTION", "Segmentation fault",
                   "terminate called", "Assertion", "LeakSanitizer")


def limites_du_jeu():
    """Vraies limites de l'énoncé, fixées une fois dans jeu.json (outils/jour_j.py)."""
    import json
    try:
        with open(os.path.join(RACINE, "jeu.json"), encoding="utf-8") as f:
            j = json.load(f)
        return j.get("limite_tour_ms") or 50, j.get("limite_premier_tour_ms") or 1000
    except (OSError, ValueError):
        return 50, 1000


def empreinte(chemin):
    """Identifie le code exact testé (même code = même empreinte, quel que soit le fichier)."""
    import hashlib
    with open(chemin, encoding="utf-8") as f:      # lu comme cg.py (texte) : mêmes empreintes
        return hashlib.sha1(f.read().encode()).hexdigest()[:12]


def compiler(sortie, flags, nom):
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        sys.exit("ECHEC : aucun compilateur C++ (g++) trouvé")
    r = subprocess.run([cxx, *flags, SOURCE, "-o", sortie], capture_output=True, text=True)
    avertissements = [l for l in r.stderr.splitlines() if "warning:" in l]
    if r.returncode != 0:
        print(f"ECHEC : bot.cpp ne compile pas ({nom})\n{r.stderr}")
        sys.exit(1)
    return avertissements


def executer(exe, entree):
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0",
               UBSAN_OPTIONS="print_stacktrace=1")
    try:
        return subprocess.run([exe], input=entree, capture_output=True, text=True,
                              timeout=60, env=env)
    except subprocess.TimeoutExpired:
        return None


def tester(fichier, limite_ms, limite_premier_ms):
    nom = os.path.relpath(fichier, RACINE)
    with open(fichier, encoding="utf-8") as f:
        entree = f.read()
    ok = True

    # 1. Sécurité
    r = executer(EXE_SECU, entree)
    if r is None:
        print(f"  ECHEC  {nom} : le bot ne termine pas (boucle infinie ?)")
        return False
    plantage = [l for l in r.stderr.splitlines() if any(s in l for s in SIGNES_PLANTAGE)]
    if r.returncode != 0 or plantage:
        ok = False
        print(f"  ECHEC  {nom} : plantage détecté (code {r.returncode})")
        lignes = r.stderr.strip().splitlines()
        debut = next((i for i, l in enumerate(lignes) if any(s in l for s in SIGNES_PLANTAGE)), 0)
        print("         " + "\n         ".join(lignes[debut:debut + 15]))

    # 2. Vitesse
    r = executer(EXE_VITE, entree)
    if r is None:
        print(f"  ECHEC  {nom} : le bot ne termine pas (boucle infinie ?)")
        return False
    sorties = [l for l in r.stdout.splitlines() if l.strip()]
    temps = [(int(m.group(1)), float(m.group(2)))
             for m in (MOTIF_TOUR.match(l) for l in r.stderr.splitlines()) if m]
    ecarts = [l for l in r.stderr.splitlines() if "ECART" in l]
    if ecarts:
        ok = False
        print(f"  ECHEC  {nom} : la simulation diffère de l'arbitre ({len(ecarts)} tours) : {ecarts[0].strip()}")
    if len(sorties) != len(temps):
        ok = False
        print(f"  ECHEC  {nom} : {len(sorties)} lignes en sortie pour {len(temps)} tours")
    for tour, ms in temps:
        lim = limite_premier_ms if tour == 0 else limite_ms
        if ms > lim:
            ok = False
            print(f"  ECHEC  {nom} : tour {tour} = {ms:.1f} ms (limite {lim} ms)")
    profondeurs = re.findall(r"profondeur (\d+)", r.stderr)

    pire = max((ms for t, ms in temps if t > 0), default=0.0)
    hors_premier = [ms for t, ms in temps if t > 0]
    prof = list(map(int, profondeurs))
    info = f", profondeur min {min(prof)}" if prof else ""
    RESULTATS.append({"fichier": nom, "ok": ok, "tours": len(temps), "pire_ms": round(pire, 1),
                      "moy_ms": round(sum(hors_premier) / len(hors_premier), 1) if hors_premier else None,
                      "profondeur_min": min(prof) if prof else None,
                      "profondeur_moy": round(sum(prof) / len(prof), 1) if prof else None})
    print(f"  {'OK   ' if ok else 'ECHEC'}  {nom} : {len(temps)} tours, "
          f"pire tour (hors 1er) {pire:.1f} ms{info}")
    return ok


def main():
    global SOURCE
    ap = argparse.ArgumentParser()
    ap.add_argument("fichiers", nargs="*")
    lim_tour, lim_premier = limites_du_jeu()
    ap.add_argument("--limite", type=float, default=lim_tour, help=f"ms par tour (défaut jeu.json : {lim_tour})")
    ap.add_argument("--limite-premier", type=float, default=lim_premier, help=f"ms au 1er tour (défaut jeu.json : {lim_premier})")
    ap.add_argument("--source", default=SOURCE, help="fichier C++ à tester (défaut bot.cpp)")
    args = ap.parse_args()
    SOURCE = os.path.abspath(args.source)

    os.makedirs(BUILD, exist_ok=True)
    print("Compilation sécurité (sanitizers)…")
    avert = compiler(EXE_SECU, FLAGS_SECU, "sécurité")
    print("Compilation vitesse (comme CodinGame)…")
    compiler(EXE_VITE, FLAGS_VITE, "vitesse")
    for a in avert[:10]:
        print(f"  avertissement : {os.path.basename(a)}")

    dossier_bot = os.path.dirname(SOURCE)
    if os.path.basename(dossier_bot) == "versions":      # une version archivée : tests/ du jeu
        dossier_bot = os.path.dirname(dossier_bot)
    fichiers = args.fichiers or sorted(glob.glob(os.path.join(dossier_bot, "tests", "*.txt")))
    if not fichiers:
        sys.exit("Aucun fichier de test dans tests/")

    print(f"\nTest de {os.path.relpath(SOURCE, RACINE)} (limite {args.limite} ms/tour, {args.limite_premier} ms au 1er tour)")
    resultats = [tester(f, args.limite, args.limite_premier) for f in fichiers]
    os.makedirs(os.path.join(RACINE, "donnees"), exist_ok=True)
    import datetime
    import json
    with open(os.path.join(RACINE, "donnees", "tests.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                            "source": os.path.relpath(SOURCE, RACINE), "empreinte": empreinte(SOURCE),
                            "limite_ms": args.limite, "limite_premier_ms": args.limite_premier,
                            "ok": all(resultats), "avertissements": len(avert),
                            "fichiers": RESULTATS}, ensure_ascii=False) + "\n")
    if all(resultats):
        print("\nTOUT EST OK : vous pouvez soumettre.")
    else:
        print("\nNE PAS SOUMETTRE : corrigez d'abord les échecs.")
        sys.exit(1)


if __name__ == "__main__":
    main()
