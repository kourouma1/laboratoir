#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ARÈNE LOCALE pour n'importe quel jeu : comparer deux versions sans l'API (aucun quota,
autant de parties que votre machine peut en jouer).

  python3 outils/arene.py bot.cpp versions/MEILLEURE.cpp -n 40
  python3 outils/arene.py entrainement/tron/bot.cpp entrainement/tron/versions/v4_fin_de_partie.cpp --joueurs 3 -n 30

Seules les RÈGLES dépendent du jeu : elles vont dans arbitre.py, à côté du bot
(modèle commenté : modeles/arbitre_modele.py ; exemple complet : entrainement/tron/arbitre.py).

Pour chaque paire, la nouvelle version joue une partie, puis la référence rejoue EXACTEMENT
la même (même graine, donc même carte, même place, mêmes adversaires). On compare leur rang.
Le résultat est enregistré dans donnees/comparaisons.jsonl : il apparaît dans le tableau de
bord (Analyses et Qualité des versions), comme pour cg.py comparer.

ATTENTION : l'arène locale est aussi juste que arbitre.py. Si arbitre.py se trompe sur une
règle, l'arène se trompe. Vérifiez toujours la version retenue avec cg.py test / comparer
(le vrai arbitre de CodinGame) avant de la soumettre.
"""
import argparse
import collections
import concurrent.futures
import itertools
import datetime
import hashlib
import importlib.util
import json
import math
import os
import random
import select
import shutil
import subprocess
import sys
import time

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(RACINE, "build", "arene")
FLAGS = ["-std=gnu++17", "-DLOCAL"]          # comme tester.py (vitesse) : le #pragma O3 du fichier s'applique


# =============================================================================
# Base des arbitres : arbitre.py définit  class Arbitre(ArbitreBase)
# =============================================================================
class ArbitreBase:
    """Ce que l'arène fournit à chaque arbitre. Voir modeles/arbitre_modele.py."""
    JOUEURS = (2, 2)               # nombre de joueurs possible (min, max)
    LIMITE_PREMIER_TOUR_MS = 1000  # vraies limites de l'énoncé
    LIMITE_TOUR_MS = 50
    SIMULTANE = True               # True : tous répondent puis on applique ; False : chacun son tour
    MAX_TOURS = 200

    def __init__(self, nb_joueurs, rng):
        self.n = nb_joueurs
        self.rng = rng             # random.Random : SEULE source de hasard (même graine = même partie)
        self.tour = 0
        self.elimine = {}          # joueur -> (tour, cause)

    def actif(self, j):
        return j not in self.elimine

    def eliminer(self, j, cause):
        if j not in self.elimine:
            self.elimine[j] = (self.tour, cause)

    def actifs(self):
        return [j for j in range(self.n) if self.actif(j)]

    # --- à écrire dans arbitre.py ---
    def entree_initiale(self, j):
        return ""

    def entree_tour(self, j):
        raise NotImplementedError("arbitre.py : entree_tour(j) n'est pas écrite")

    def lignes_attendues(self, j):
        return 1

    def appliquer(self, sorties):
        raise NotImplementedError("arbitre.py : appliquer(sorties) n'est pas écrite")

    def fini(self):
        return len(self.actifs()) <= 1 or self.tour >= self.MAX_TOURS

    def scores(self):
        return [0] * self.n


def charger_arbitre(chemin):
    if not os.path.exists(chemin):
        sys.exit(f"Arbitre introuvable : {os.path.relpath(chemin, RACINE)}\n"
                 f"  Copiez modeles/arbitre_modele.py à cet endroit et écrivez les règles du jeu.")
    sys.modules.setdefault("arene", sys.modules[__name__])   # « from arene import ArbitreBase »
    spec = importlib.util.spec_from_file_location("arbitre_jeu", chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "Arbitre"):
        sys.exit(f"{chemin} doit définir une classe Arbitre(ArbitreBase)")
    return module.Arbitre


# =============================================================================
# Un bot : processus, envoi des entrées, lecture des sorties avec chrono
# =============================================================================
class Bot:
    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, bufsize=0)
        self.tampon = b""
        self.pire_ms = 0.0

    def demander(self, texte, nb_lignes, limite_s):
        """Envoie l'entrée ; renvoie (lignes, ms) ou (None, ms) si timeout / plantage."""
        debut = time.perf_counter()
        try:
            if texte:
                self.p.stdin.write(texte.encode())
                self.p.stdin.flush()
        except (BrokenPipeError, OSError):
            return None, 0.0
        fd = self.p.stdout.fileno()
        while self.tampon.count(b"\n") < nb_lignes:
            reste = limite_s - (time.perf_counter() - debut)
            if reste <= 0:
                return None, (time.perf_counter() - debut) * 1000
            prets, _, _ = select.select([fd], [], [], reste)
            if not prets:
                return None, (time.perf_counter() - debut) * 1000
            morceau = os.read(fd, 65536)
            if not morceau:                       # le bot s'est arrêté (plantage)
                return None, (time.perf_counter() - debut) * 1000
            self.tampon += morceau
        lignes = []
        for _ in range(nb_lignes):
            ligne, self.tampon = self.tampon.split(b"\n", 1)
            lignes.append(ligne.decode(errors="replace").strip())
        ms = (time.perf_counter() - debut) * 1000
        self.pire_ms = max(self.pire_ms, ms)
        return lignes, ms

    def fermer(self):
        try:
            self.p.kill()
            self.p.wait(timeout=2)
        except Exception:
            pass


def texte(entree):
    if not entree:
        return ""
    return entree if entree.endswith("\n") else entree + "\n"


def partie(Arbitre, exes, graine, limite_ms):
    """Joue une partie. Renvoie (rangs, causes, pire_ms) ; rang 0 = vainqueur."""
    n = len(exes)
    arb = Arbitre(n, random.Random(graine))
    bots = [Bot(e) for e in exes]
    pire = [0.0] * n
    deja_init = [False] * n

    def interroger(j):
        entree = ""
        if not deja_init[j]:
            entree += texte(arb.entree_initiale(j))
            deja_init[j] = True
        entree += texte(arb.entree_tour(j))
        premier = arb.tour == 0
        lim = (max(limite_ms, arb.LIMITE_PREMIER_TOUR_MS) if premier else limite_ms) / 1000
        lignes, ms = bots[j].demander(entree, arb.lignes_attendues(j), lim)
        pire[j] = max(pire[j], ms) if not premier else pire[j]
        if lignes is None:
            arb.eliminer(j, f"timeout ou plantage ({ms:.0f} ms)")
            bots[j].fermer()
            return None
        return "\n".join(lignes)

    try:
        while not arb.fini():
            if arb.SIMULTANE:
                sorties = {}
                for j in arb.actifs():
                    s = interroger(j)
                    if s is not None:
                        sorties[j] = s
                for j, cause in (arb.appliquer(sorties) or {}).items():
                    arb.eliminer(j, cause)
            else:
                for j in range(n):
                    if arb.fini():
                        break
                    if not arb.actif(j):
                        continue
                    s = interroger(j)
                    if s is None:
                        continue
                    for k, cause in (arb.appliquer({j: s}) or {}).items():
                        arb.eliminer(k, cause)
            arb.tour += 1
    finally:
        for b in bots:
            b.fermer()

    # Classement : les non-éliminés devant, puis les éliminés les plus tardifs ; puis le score.
    scores = arb.scores()
    cle = lambda j: (j not in arb.elimine, arb.elimine.get(j, (10 ** 9, ""))[0], scores[j])
    ordre = sorted(range(n), key=cle, reverse=True)
    rangs = [0] * n
    for r, j in enumerate(ordre):
        rangs[j] = r if r == 0 or cle(j) != cle(ordre[r - 1]) else rangs[ordre[r - 1]]
    causes = [arb.elimine.get(j, (0, ""))[1] for j in range(n)]
    return rangs, causes, pire


# =============================================================================
# Comparaison par paires
# =============================================================================
def empreinte(chemin):
    with open(chemin, encoding="utf-8") as f:     # même calcul que tester.py et cg.py
        return hashlib.sha1(f.read().encode()).hexdigest()[:12]


def compiler(source):
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        sys.exit("Aucun compilateur C++ (g++) trouvé")
    os.makedirs(BUILD, exist_ok=True)
    exe = os.path.join(BUILD, empreinte(source))
    if not os.path.exists(exe):
        r = subprocess.run([cxx, *FLAGS, source, "-o", exe], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"{os.path.relpath(source, RACINE)} ne compile pas :\n{r.stderr}")
    return exe


def jouer_tout(jouer_paire, plans, paralleles, arreter=lambda: False):
    """Joue les paires en parallèle, dans l'ordre ; n'en lance plus dès que arreter() est vrai."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, paralleles)) as pool:
        suite = iter(plans)
        en_cours = collections.deque(pool.submit(jouer_paire, p) for p in itertools.islice(suite, max(1, paralleles)))
        while en_cours:
            yield en_cours.popleft().result()
            if not arreter():
                plan = next(suite, None)
                if plan is not None:
                    en_cours.append(pool.submit(jouer_paire, plan))


# ---------- Elo et test séquentiel (SPRT, comme les testeurs de moteurs d'échecs) ----------
def elo(score):
    score = min(max(score, 0.001), 0.999)
    return -400 * math.log10(1 / score - 1)


def ecart_elo(points_a, points_b):
    """Écart d'Elo estimé entre A et B (parties appariées) et son intervalle à 95 %."""
    n = len(points_a)
    if n < 2:
        return None
    d = [a - b for a, b in zip(points_a, points_b)]
    moy = sum(d) / n
    et = math.sqrt(sum((x - moy) ** 2 for x in d) / (n - 1)) / math.sqrt(n)
    base = sum(points_b) / n
    f = lambda delta: elo(base + delta) - elo(base)
    return f(moy), f(moy - 1.96 * et), f(moy + 1.96 * et)


DIRECT = os.path.join(RACINE, "tableau", "arene.js")


def ecrire_direct(etat):
    """Progression lue par le tableau de bord toutes les 10 s (tableau/arene.js, non versionné)."""
    etat["maj"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        os.makedirs(os.path.dirname(DIRECT), exist_ok=True)
        with open(DIRECT + ".tmp", "w", encoding="utf-8") as f:
            f.write("window.ARENE = " + json.dumps(etat, ensure_ascii=False) + ";\n")
        os.replace(DIRECT + ".tmp", DIRECT)
    except OSError:
        pass  # le suivi en direct ne doit jamais arrêter l'arène


class Sprt:
    """Test séquentiel : s'arrête dès que « gain d'au moins ELO1 » ou « aucun gain » est établi.
    Erreurs 5 % / 5 %. Sur les paires décidées (les égalités ne comptent pas)."""
    def __init__(self, elo1, alpha=0.05, beta=0.05):
        self.p1 = 1 / (1 + 10 ** (-elo1 / 400))
        self.bas, self.haut = math.log(beta / (1 - alpha)), math.log((1 - beta) / alpha)
        self.llr = 0.0
        self.decision = None

    def ajouter(self, verdict):
        if verdict == "nouveau_mieux":
            self.llr += math.log(self.p1 / 0.5)
        elif verdict == "reference_mieux":
            self.llr += math.log((1 - self.p1) / 0.5)
        if self.llr >= self.haut:
            self.decision = "meilleur"
        elif self.llr <= self.bas:
            self.decision = "pas_meilleur"


def proba_hasard(a, b):
    n = a + b
    return 1.0 if n == 0 else sum(math.comb(n, k) for k in range(a, n + 1)) / 2 ** n


def dossier_jeu(source):
    d = os.path.dirname(os.path.abspath(source))
    return os.path.dirname(d) if os.path.basename(d) == "versions" else d


def main():
    ap = argparse.ArgumentParser(description="Arène locale : comparaison par paires de deux versions")
    ap.add_argument("nouveau", help="fichier .cpp de la version candidate")
    ap.add_argument("reference", help="fichier .cpp de la version à battre")
    ap.add_argument("--adv", nargs="*", help="adversaires (.cpp) ; défaut : la référence")
    ap.add_argument("--joueurs", type=int, help="joueurs par partie ; défaut : le minimum du jeu")
    ap.add_argument("-n", type=int, help="nombre de paires (défaut 100 ; avec --sprt : maximum, défaut 1000)")
    ap.add_argument("--sprt", type=float, nargs="?", const=50, metavar="ELO",
                    help="s'arrêter dès que c'est prouvé : gain d'au moins ELO (défaut 50) ou pas de gain")
    ap.add_argument("--limite", type=float, help="ms par tour ; défaut : LIMITE_TOUR_MS de l'arbitre")
    ap.add_argument("--graine", type=int, default=2026)
    coeurs = max(1, (os.cpu_count() or 2) // 2)
    ap.add_argument("--paralleles", type=int, default=coeurs, help=f"paires jouées en même temps (défaut {coeurs})")
    ap.add_argument("--arbitre", help="défaut : arbitre.py du dossier du bot")
    args = ap.parse_args()
    if args.n is None:
        args.n = 1000 if args.sprt else 100

    chemin_arbitre = args.arbitre or os.path.join(dossier_jeu(args.nouveau), "arbitre.py")
    Arbitre = charger_arbitre(os.path.abspath(chemin_arbitre))
    jmin, jmax = Arbitre.JOUEURS
    n = args.joueurs or jmin
    if not jmin <= n <= jmax:
        sys.exit(f"Ce jeu se joue de {jmin} à {jmax} joueurs.")
    limite = args.limite or Arbitre.LIMITE_TOUR_MS

    exe_a, exe_b = compiler(args.nouveau), compiler(args.reference)
    adv_src = args.adv or [args.reference]
    exe_adv = [compiler(a) for a in adv_src]
    nom_a, nom_b = os.path.relpath(args.nouveau, RACINE), os.path.relpath(args.reference, RACINE)
    print(f"  Arbitre : {os.path.relpath(chemin_arbitre, RACINE)}")
    print(f"  {'au plus ' if args.sprt else ''}{args.n} paires, {n} joueurs, limite {limite:.0f} ms/tour, "
          f"{args.paralleles} en parallèle" + (f", arrêt dès que prouvé (gain visé {args.sprt:g} Elo)" if args.sprt else ""))
    print(f"  NOUVEAU   {nom_a}\n  RÉFÉRENCE {nom_b}\n  ADVERSAIRES {', '.join(os.path.basename(a) for a in adv_src)}\n")

    rng = random.Random(args.graine)
    plans = []
    for i in range(args.n):
        place = i % n
        adversaires = [exe_adv[(i + k) % len(exe_adv)] for k in range(n - 1)]
        plans.append((i, rng.randrange(10 ** 9), place, adversaires))

    def jouer_paire(plan):
        i, graine, place, adversaires = plan
        res = {}
        for cle, exe in (("A", exe_a), ("B", exe_b)):
            exes = list(adversaires)
            exes.insert(place, exe)
            rangs, causes, pire = partie(Arbitre, exes, graine, limite)
            res[cle] = (rangs[place], causes[place], pire[place])
        return plan, res

    stats = {"A": {"pts": 0.0, "V": 0, "j": 0, "inc": 0, "pire_ms": 0.0},
             "B": {"pts": 0.0, "V": 0, "j": 0, "inc": 0, "pire_ms": 0.0}}
    a_mieux = b_mieux = egal = 0
    paires, pts_a, pts_b = [], [], []
    sprt = Sprt(args.sprt) if args.sprt else None
    direct = {"debut": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "en_cours": True,
              "jeu": os.path.basename(dossier_jeu(args.nouveau)), "nouveau": nom_a, "reference": nom_b,
              "adversaires": [os.path.basename(a) for a in adv_src], "joueurs": n, "max": args.n,
              "paralleles": args.paralleles, "limite_ms": limite,
              "sprt": {"elo": args.sprt, "llr": 0.0, "bas": sprt.bas, "haut": sprt.haut} if sprt else None}

    def maj_direct():
        A, B = stats["A"], stats["B"]
        e = ecart_elo(pts_a, pts_b)
        direct.update(joue=len(paires), nouveau_mieux=a_mieux, reference_mieux=b_mieux, pareil=egal,
                      elo=[round(x) for x in e] if e else None,
                      pts=[round(A["pts"] / max(1, A["j"]), 3), round(B["pts"] / max(1, B["j"]), 3)],
                      incidents=[A["inc"], B["inc"]], pire_ms=[round(A["pire_ms"]), round(B["pire_ms"])],
                      dernieres=[p["verdict"] for p in paires[-40:]])
        if sprt:
            direct["sprt"]["llr"] = round(sprt.llr, 3)
        ecrire_direct(direct)

    maj_direct()
    try:
        resultats = jouer_tout(jouer_paire, plans, args.paralleles,
                               arreter=lambda: bool(sprt and sprt.decision))
        for k, (plan, res) in enumerate(resultats, 1):
            i, graine, place, _ = plan
            for cle in "AB":
                rang, cause, pire = res[cle]
                s = stats[cle]
                s["j"] += 1
                s["pts"] += (n - 1 - rang) / (n - 1)
                s["V"] += rang == 0
                s["inc"] += cause.startswith(("timeout", "sortie invalide"))
                s["pire_ms"] = max(s["pire_ms"], pire)
                (pts_a if cle == "A" else pts_b).append((n - 1 - rang) / (n - 1))
            ra, rb = res["A"][0], res["B"][0]
            if ra < rb:
                a_mieux += 1; verdict = "nouveau_mieux"
            elif ra > rb:
                b_mieux += 1; verdict = "reference_mieux"
            else:
                egal += 1; verdict = "pareil"
            if sprt:
                sprt.ajouter(verdict)
            note = lambda c: f" ({c})" if c else ""
            print(f"  [{k:>3}/{args.n}] graine {graine:<10} place {place}  NOUVEAU {ra + 1}ᵉ{note(res['A'][1])}"
                  f"  RÉFÉRENCE {rb + 1}ᵉ{note(res['B'][1])}  -> {verdict.replace('_', ' ')}")
            fmt = lambda r: "V" if r == 0 else f"{r + 1}e"
            paires.append({"adversaire": "+".join(os.path.basename(a) for a in adv_src), "options": f"graine {graine}",
                           "nouveau": fmt(ra), "reference": fmt(rb), "verdict": verdict,
                           "incidents_nouveau": int(res["A"][1].startswith(("timeout", "sortie invalide"))),
                           "incidents_reference": int(res["B"][1].startswith(("timeout", "sortie invalide"))),
                           "partie_nouveau": None, "partie_reference": None})
            maj_direct()

    except NotImplementedError as e:
        sys.exit(f"\n  arbitre.py n'est pas encore rempli : « {e} » reste à écrire "
                 f"(voir les >>> À ÉCRIRE <<< et l'exemple entrainement/tron/arbitre.py).")

    p_a, p_b = proba_hasard(a_mieux, b_mieux), proba_hasard(b_mieux, a_mieux)
    A, B = stats["A"], stats["B"]
    joue = max(1, len(paires))
    print(f"\n  {len(paires)} paires jouées" + (f" sur {args.n} au plus (arrêt anticipé)" if len(paires) < args.n else ""))
    print(f"  Points moyens (1 = 1ᵉʳ, 0 = dernier) : NOUVEAU {A['pts'] / joue:.2f}  RÉFÉRENCE {B['pts'] / joue:.2f}")
    e = ecart_elo(pts_a, pts_b)
    if e:
        print(f"  Écart estimé : {e[0]:+.0f} Elo (95 % de chances entre {e[1]:+.0f} et {e[2]:+.0f})")
    print(f"  Paires : NOUVEAU mieux {a_mieux} | RÉFÉRENCE mieux {b_mieux} | pareil {egal}")
    print(f"  Timeouts / sorties invalides : NOUVEAU {A['inc']}  RÉFÉRENCE {B['inc']}")
    print(f"  Pire tour mesuré : NOUVEAU {A['pire_ms']:.0f} ms  RÉFÉRENCE {B['pire_ms']:.0f} ms  (limite {limite:.0f})")
    if A["inc"]:
        code, texte_v = "incidents", "NE PAS SOUMETTRE (timeouts ou sorties invalides)"
    elif sprt and sprt.decision == "meilleur":
        code, texte_v = "meilleur", f"NOUVEAU MEILLEUR (test séquentiel : gain d'au moins {args.sprt:g} Elo probable, erreur 5 %)"
    elif sprt and p_b < 0.05:
        code, texte_v = "moins_bon", f"NOUVEAU MOINS BON (risque de hasard {100 * p_b:.1f} %)"
    elif sprt and sprt.decision == "pas_meilleur":
        code, texte_v = "non_prouve", f"PAS DE GAIN de {args.sprt:g} Elo (test séquentiel, erreur 5 %) : on garde la référence"
    elif sprt:
        code, texte_v = "non_prouve", f"PAS ENCORE TRANCHÉ après {len(paires)} paires : relancer avec un -n plus grand"
    elif p_a < 0.05:
        code, texte_v = "meilleur", f"NOUVEAU MEILLEUR (risque de hasard {100 * p_a:.1f} %)"
    elif p_b < 0.05:
        code, texte_v = "moins_bon", f"NOUVEAU MOINS BON (risque de hasard {100 * p_b:.1f} %)"
    elif a_mieux == b_mieux == 0:
        code, texte_v = "aucune", "AUCUNE DIFFÉRENCE (les deux jouent pareil)"
    else:
        code, texte_v = "non_prouve", f"PAS DE DIFFÉRENCE PROUVÉE (risque de hasard {100 * min(p_a, p_b):.0f} %) : plus de paires"
    print(f"  VERDICT : {texte_v}")
    maj_direct()
    direct.update(en_cours=False, verdict=code, texte=texte_v)
    ecrire_direct(direct)
    if code == "meilleur":
        print("  Avant de soumettre : confirmez avec le vrai arbitre (cg.py comparer), l'arène n'est juste que si arbitre.py l'est.")

    os.makedirs(os.path.join(RACINE, "donnees"), exist_ok=True)
    cible = "local/" + os.path.basename(dossier_jeu(args.nouveau))
    with open(os.path.join(RACINE, "donnees", "comparaisons.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "cible": cible, "source": "arène locale", "joueurs": n, "limite_ms": limite,
            "nouveau": nom_a, "reference": nom_b,
            "empreinte_nouveau": empreinte(args.nouveau), "empreinte_reference": empreinte(args.reference),
            "panel": [os.path.basename(a) for a in adv_src],
            "stats": {k: {c: (round(v, 2) if isinstance(v, float) else v) for c, v in s.items()} for k, s in stats.items()},
            "nouveau_mieux": a_mieux, "reference_mieux": b_mieux, "pareil": egal,
            "risque_hasard": round(min(p_a, 1.0), 4),
            "elo": [round(x) for x in e] if e else None, "sprt_elo": args.sprt, "verdict": code, "texte": texte_v, "paires": paires,
        }, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
