#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Client de l'API Agent CodinGame (https://www.codingame.com/api/v1)
==================================================================
Python 3 standard uniquement (aucune installation nécessaire). Envoie bot.cpp en C++.

Mise en route (une seule fois par personne) :
  python3 outils/cg.py connexion                 # ouvre une page d'autorisation CodinGame
  python3 outils/cg.py defis                     # liste les compétitions en cours
  python3 outils/cg.py cible <public_id>         # choisit la compétition (ou --puzzle pour l'entraînement)
  python3 outils/cg.py enonce                    # enregistre l'énoncé dans enonce.md

Pendant l'épreuve :
  python3 outils/cg.py test                      # 1 partie de test de bot.cpp contre l'adversaire par défaut
  python3 outils/cg.py test --adv boss --extraire   # + sauve les entrées réelles dans tests/
  python3 outils/cg.py serie 10                  # 10 parties bot.cpp contre NOTRE soumission actuelle
  python3 outils/cg.py adversaires               # agent_id des meilleurs joueurs (pour --adv)
  python3 outils/cg.py comparer bot.cpp -n 10 --top 3   # nouvelle version contre versions/MEILLEURE.cpp,
                                                        # sur les MÊMES parties, avec verdict chiffré
  python3 outils/cg.py soumettre "message"       # tester.py + confirmation + soumission + sauvegarde
  python3 outils/cg.py progres --suivre          # avancement des matchs de classement, rang, ligue
  python3 outils/cg.py combats                   # victoires / défaites des matchs de classement
  python3 outils/cg.py classement --pays GN      # classement (filtre pays, ou --autour)
  python3 outils/cg.py log <game_id>             # journal texte d'une partie
  python3 outils/cg.py limites                   # quotas restants (soumissions, parties de test)

Entraînement sur un puzzle sans changer la cible :
  python3 outils/cg.py --puzzle tron-battle test --code entrainement/tron/bot.cpp

Le jeton est rangé dans ~/.config/codingame/token (jamais affiché, jamais dans le projet).
"""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.codingame.com/api/v1"
LANGAGE = "C++"
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOT = os.path.join(RACINE, "bot.cpp")
FICHIER_CIBLE = os.path.join(RACINE, "outils", "cible.json")
DOSSIER_LOGS = os.path.join(RACINE, "logs")
DOSSIER_TESTS = os.path.join(RACINE, "tests")
FICHIER_TOKEN = os.path.expanduser("~/.config/codingame/token")
DOSSIER_DONNEES = os.path.join(RACINE, "donnees")   # historique lu par le tableau de bord


def enregistrer(nom, objet):
    """Ajoute une ligne JSON à donnees/<nom>.jsonl (historique pour tableau/index.html)."""
    os.makedirs(DOSSIER_DONNEES, exist_ok=True)
    objet = dict(objet, date=datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    with open(os.path.join(DOSSIER_DONNEES, nom + ".jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(objet, ensure_ascii=False) + "\n")


def nom_cible():
    c = charger_cible()
    return f"{c['type']}/{c['id']}"


def enregistrer_progres(p):
    boss = p.get("league_boss") or {}
    enregistrer("progres", {
        "cible": nom_cible(), "ligue": p.get("league"), "score": p.get("score"),
        "rang": p.get("rank"), "total": p.get("total"), "rang_ligue": p.get("league_rank"),
        "total_ligue": p.get("league_total"), "pourcentage": p.get("percentage"),
        "boss": boss.get("name"), "score_boss": boss.get("score"),
        "soumission": p.get("submission_id"), "promotion": p.get("eligible_for_promotion")})


# =============================================================================
# Accès HTTP
# =============================================================================
class ErreurAPI(Exception):
    def __init__(self, statut, corps):
        super().__init__(statut)
        self.statut = statut
        self.corps = corps if isinstance(corps, dict) else {"detail": str(corps)}

    def __str__(self):
        c = self.corps
        morceaux = [f"HTTP {self.statut}"]
        for cle in ("code", "title", "error", "detail", "error_description", "hint"):
            if c.get(cle):
                morceaux.append(f"{cle}: {c[cle]}")
        return " | ".join(morceaux)


def lire_token():
    try:
        with open(FICHIER_TOKEN, encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def requete(methode, chemin, corps=None, params=None, formulaire=False, essais=6):
    url = BASE + chemin
    if params:
        url += "?" + urllib.parse.urlencode(params)
    entetes = {"Accept": "application/json", "User-Agent": "odc-bot-outils/1.0"}
    donnees = None
    if corps is not None:
        if formulaire:
            donnees = urllib.parse.urlencode(corps).encode()
            entetes["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            donnees = json.dumps(corps).encode()
            entetes["Content-Type"] = "application/json"
    token = lire_token()
    if token:
        entetes["Authorization"] = "Bearer " + token

    for essai in range(essais):
        req = urllib.request.Request(url, data=donnees, headers=entetes, method=methode)
        try:
            with urllib.request.urlopen(req, timeout=90) as rep:
                texte = rep.read().decode("utf-8", errors="replace")
                if "json" in rep.headers.get("Content-Type", ""):
                    return json.loads(texte)
                return texte
        except urllib.error.HTTPError as e:
            texte = e.read().decode("utf-8", errors="replace")
            try:
                corps_err = json.loads(texte)
            except ValueError:
                corps_err = {"detail": texte[:500]}
            if e.code == 429 and essai < essais - 1:
                attente = int(e.headers.get("Retry-After") or corps_err.get("retry_after_seconds") or 30)
                print(f"  (quota atteint, attente {attente} s…)", file=sys.stderr)
                time.sleep(attente + 1)
                continue
            raise ErreurAPI(e.code, corps_err)
        except urllib.error.URLError as e:
            if essai < essais - 1:
                print(f"  (réseau : {e.reason}, nouvel essai dans 5 s…)", file=sys.stderr)
                time.sleep(5)
                continue
            raise
    raise RuntimeError("trop d'essais")


# =============================================================================
# Cible (compétition ou puzzle d'entraînement)
# =============================================================================
CIBLE_FORCEE = None   # rempli par l'option --puzzle


def charger_cible():
    if CIBLE_FORCEE:
        return CIBLE_FORCEE
    try:
        with open(FICHIER_CIBLE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        sys.exit("Aucune cible. Faites d'abord : python3 outils/cg.py cible <public_id>  (ou --puzzle <id>)")


def chemin_cible():
    c = charger_cible()
    return f"/{c['type']}/{c['id']}"


def charger_jeu():
    """jeu.json : vraies limites du jeu de la compétition (rempli par outils/jour_j.py)."""
    try:
        with open(os.path.join(RACINE, "jeu.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def lire_code(fichier):
    with open(fichier, encoding="utf-8") as f:
        return f.read()


def maintenant():
    return datetime.datetime.now().strftime("%H%M%S")


# =============================================================================
# Parties de test : lancement + analyse du journal
# =============================================================================
def attendre_partie(rep):
    while isinstance(rep, dict) and rep.get("status") == "running":
        rep = requete("GET", f"/test-games/{rep['test_game_id']}", params={"wait": 30, "format": "json"})
    return rep


def lancer_partie(code, adversaires, seed=None, options=None):
    corps = {"language": LANGAGE, "code": code, "opponents": adversaires}
    if options:
        corps["game_options"] = options
    elif seed is not None:
        corps["game_options"] = f"seed={seed}"
    params = {"wait": 30, "format": "json"}
    try:
        rep = requete("POST", chemin_cible() + "/test-games", corps, params=params)
    except ErreurAPI as e:
        if e.statut == 409 and e.corps.get("test_game_id"):      # une partie tourne déjà
            print("  (une partie de test tourne déjà, on attend qu'elle finisse…)")
            attendre_partie({"status": "running", "test_game_id": e.corps["test_game_id"]})
            rep = requete("POST", chemin_cible() + "/test-games", corps, params=params)
        else:
            raise
    return attendre_partie(rep)


def index_moi(log):
    for a in log.get("agents") or []:
        if a.get("me") or a.get("agent_id") == -1:
            return a.get("index")
    return 0


def resultat(log):
    """Renvoie ('V' | 'N' | 'D' | '?', texte). V = victoire, N = égalité, D = défaite."""
    agents = log.get("agents") or []
    moi = index_moi(log)
    rangs = {}
    for a in agents:
        if a.get("rank") is not None:
            rangs[a.get("index")] = a["rank"]
    if not rangs and isinstance(log.get("ranking"), list):
        rangs = {i: r for i, r in enumerate(log["ranking"])}
    scores = log.get("scores")
    texte = f"scores={scores}" if scores is not None else ""
    if moi not in rangs:
        return "?", texte
    meilleur = min(rangs.values())
    if rangs[moi] != meilleur:
        return "D", texte
    if list(rangs.values()).count(meilleur) > 1:
        return "N", texte
    return "V", texte


def erreurs_moi(log):
    moi = index_moi(log)
    lignes = []
    for fr in log.get("frames") or []:
        if fr.get("agent") not in (None, moi):
            continue
        err = fr.get("error")
        if err:
            lignes.append(f"tour {fr.get('frame')}: ligne {err.get('line')} : {err.get('message')}")
    return lignes


def extraire_entrees(log):
    """Récupère les lignes '<<…' que bot.cpp écrit sur stderr quand ECHO_ENTREES = true."""
    moi = index_moi(log)
    lignes = []
    for fr in log.get("frames") or []:
        if fr.get("agent") not in (None, moi):
            continue
        for l in (fr.get("stderr") or "").splitlines():
            if l.startswith("<<"):
                lignes.append(l[2:])
    return lignes


def sauver_log(log):
    os.makedirs(DOSSIER_LOGS, exist_ok=True)
    nom = os.path.join(DOSSIER_LOGS, f"partie_{log.get('game_id', maintenant())}.json")
    with open(nom, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
    return nom


def jouer_et_resumer(code, adversaires, seed=None, extraire=False, verbeux=True, dossier_tests=DOSSIER_TESTS):
    if extraire:
        code = code.replace("constexpr bool ECHO_ENTREES = false;", "constexpr bool ECHO_ENTREES = true;", 1)
    rep = lancer_partie(code, adversaires, seed)
    if rep.get("status") == "failed":
        print(f"  ECHEC de la partie : {rep.get('failure')}  {rep.get('hint') or ''}")
        return "?"
    log = rep.get("log") or {}
    if not isinstance(log, dict):
        print(log)
        return "?"
    issue, texte = resultat(log)
    nom = sauver_log(log)
    if verbeux:
        noms = ", ".join(f"{a.get('name')}{' (moi)' if a.get('index') == index_moi(log) else ''}"
                         for a in log.get("agents") or [])
        print(f"  partie {log.get('game_id')} [{log.get('game_options') or ''}] : {noms}")
        print(f"  résultat : {dict(V='VICTOIRE', N='EGALITE', D='DEFAITE').get(issue, '?')}  {texte}")
        if log.get("fail_cause"):
            print(f"  cause d'échec : {log['fail_cause']}")
        for l in erreurs_moi(log)[:10]:
            print(f"  ERREUR {l}")
        print(f"  journal complet : {os.path.relpath(nom, RACINE)}")
    if extraire:
        entrees = extraire_entrees(log)
        if entrees:
            os.makedirs(dossier_tests, exist_ok=True)
            dest = os.path.join(dossier_tests, f"partie_{log.get('game_id', maintenant())}.txt")
            with open(dest, "w", encoding="utf-8") as f:
                f.write("\n".join(entrees) + "\n")
            print(f"  entrées réelles sauvées : {os.path.relpath(dest, RACINE)} "
                  f"({len(entrees)} lignes) -> utilisées par tester.py")
        else:
            print("  aucune ligne '<<' trouvée (stderr vide ou tronqué ?)")
    return issue


# =============================================================================
# Commandes
# =============================================================================
def cmd_connexion(args):
    d = requete("POST", "/auth/device", {"client_name": "odc-bot-outils"}, formulaire=True)
    print("\n  1. Ouvrez ce lien dans le navigateur où vous êtes connecté à CodinGame :")
    print(f"     {d.get('verification_uri_complete') or d.get('verification_uri')}")
    print(f"  2. Vérifiez le code : {d.get('user_code')}   puis approuvez.\n")
    intervalle = int(d.get("interval", 5))
    fin = time.time() + int(d.get("expires_in", 900))
    while time.time() < fin:
        time.sleep(intervalle)
        try:
            t = requete("POST", "/auth/token", {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": d["device_code"]}, formulaire=True, essais=1)
        except ErreurAPI as e:
            code = e.corps.get("error")
            if code == "authorization_pending":
                continue
            if code == "slow_down":
                intervalle += 5
                continue
            sys.exit(f"  Connexion refusée : {e}")
        os.makedirs(os.path.dirname(FICHIER_TOKEN), mode=0o700, exist_ok=True)
        ancien = os.umask(0o077)
        try:
            with open(FICHIER_TOKEN, "w", encoding="utf-8") as f:
                f.write(t["access_token"])
        finally:
            os.umask(ancien)
        os.chmod(FICHIER_TOKEN, 0o600)
        moi = requete("GET", "/me")
        print(f"  Connecté en tant que {moi.get('nickname')}. Jeton rangé dans {FICHIER_TOKEN}")
        return
    sys.exit("  Délai dépassé : relancez la commande.")


def cmd_moi(args):
    print(requete("GET", "/me"))


def cmd_defis(args):
    r = requete("GET", "/challenges")
    for c in r.get("challenges", []):
        print(f"  {c.get('status'):9} {c.get('public_id'):40} {c.get('title')}  ({c.get('start')} -> {c.get('end')})")


def cmd_cible(args):
    cible = {"type": "puzzles" if args.puzzle else "challenges", "id": args.id}
    with open(FICHIER_CIBLE, "w", encoding="utf-8") as f:
        json.dump(cible, f)
    print(f"  Cible : /{cible['type']}/{cible['id']}")


def cmd_inscription(args):
    c = charger_cible()
    if c["type"] != "challenges":
        sys.exit("  Inutile pour un puzzle.")
    print(requete("POST", chemin_cible() + "/register", {}))


def cmd_enonce(args):
    r = requete("GET", chemin_cible())
    if r.get("registered") is False:
        print("  Pas encore inscrit. Formulaire :", json.dumps(r.get("registration_form"), ensure_ascii=False))
        print("  -> python3 outils/cg.py inscription   (ou inscrivez-vous sur le site)")
        return
    infos = {k: r.get(k) for k in ("title", "status", "league", "players_min", "players_max",
                                    "disable_replays", "play_windows", "squad_max_size") if k in r}
    print(json.dumps(infos, ensure_ascii=False, indent=1))
    langages = [l.get("id") for l in r.get("languages") or []]
    if langages and LANGAGE not in langages:
        print(f"  ATTENTION : {LANGAGE} absent des langages : {langages}")
    if r.get("statement"):
        dest = os.path.join(RACINE, "enonce.md")
        with open(dest, "w", encoding="utf-8") as f:
            f.write(r["statement"])
        print(f"  Énoncé sauvé : {os.path.relpath(dest, RACINE)}")
    try:
        s = requete("GET", chemin_cible() + "/stub-generator")
        dest = os.path.join(RACINE, "enonce_entrees.txt")
        with open(dest, "w", encoding="utf-8") as f:
            f.write(s.get("stub_generator") or "")
        print(f"  Format des entrées sauvé : {os.path.relpath(dest, RACINE)}")
    except ErreurAPI as e:
        print(f"  (format des entrées indisponible : {e})")


def cmd_test(args):
    code = lire_code(args.code)
    jouer_et_resumer(code, args.adv or ["default"], args.seed, args.extraire,
                     dossier_tests=os.path.join(os.path.dirname(os.path.abspath(args.code)), "tests"))


def cmd_serie(args):
    code = lire_code(args.code)
    adv = args.adv or ["me"]
    compte = {"V": 0, "N": 0, "D": 0, "?": 0}
    print(f"  {args.n} parties de {os.path.relpath(args.code, RACINE)} contre {adv}")
    for i in range(args.n):
        try:
            issue = jouer_et_resumer(code, adv, verbeux=False)
        except ErreurAPI as e:
            print(f"  partie {i + 1} : erreur {e}")
            if e.statut in (401, 403, 409):
                break
            continue
        compte[issue] += 1
        joues = compte["V"] + compte["N"] + compte["D"]
        taux = 100 * (compte["V"] + 0.5 * compte["N"]) / joues if joues else 0
        print(f"  [{i + 1}/{args.n}] {issue}   V{compte['V']} N{compte['N']} D{compte['D']}  -> {taux:.0f} %")
    print("  Repère : au-dessus de ~55 % sur 20+ parties contre 'me', la nouvelle version est probablement meilleure.")


# =============================================================================
# Comparaison de deux versions sur les MÊMES parties
# =============================================================================
def incidents_moi(log):
    """Compte les défaites « gratuites » : timeout, plantage, sortie invalide."""
    moi = index_moi(log)
    timeouts = plantages = 0
    for fr in log.get("frames") or []:
        arbitre = (fr.get("referee") or "").lower()
        if f"${moi}" in arbitre and ("timeout" in arbitre or "expects" in arbitre or "invalid" in arbitre):
            timeouts += 1
        if fr.get("agent") == moi and fr.get("error"):
            plantages += 1
    return timeouts, plantages


def jouer_une(code, adversaires, options=None):
    rep = lancer_partie(code, adversaires, options=options)
    if rep.get("status") == "failed":
        return "?", {}, (0, 0), f"échec : {rep.get('failure')}"
    log = rep.get("log") or {}
    if not isinstance(log, dict):
        return "?", {}, (0, 0), "journal illisible"
    sauver_log(log)
    issue, _ = resultat(log)
    return issue, log, incidents_moi(log), ""


def wilson(gagnes, total, z=1.96):
    """Intervalle de confiance à 95 % d'un taux de victoire."""
    if total == 0:
        return 0.0, 0.0
    p = gagnes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    marge = z * ((p * (1 - p) / total + z * z / (4 * total * total)) ** 0.5) / (1 + z * z / total)
    return max(0.0, centre - marge), min(1.0, centre + marge)


def proba_hasard(a, b):
    """Test du signe : probabilité d'obtenir au moins `a` paires gagnées sur a+b par pur hasard."""
    import math
    n = a + b
    if n == 0:
        return 1.0
    return sum(math.comb(n, k) for k in range(a, n + 1)) / 2 ** n


POINTS = {"V": 1.0, "N": 0.5, "D": 0.0}


def cmd_comparer(args):
    code_a, code_b = lire_code(args.nouveau), lire_code(args.reference)
    nom_a, nom_b = os.path.relpath(args.nouveau, RACINE), os.path.relpath(args.reference, RACINE)
    panel = list(args.adv or ["boss"])
    if args.top:
        r = requete("GET", chemin_cible() + "/opponents")
        meilleurs = [str(o["agent_id"]) for o in r.get("opponents") or []
                     if not o.get("me") and not o.get("boss") and o.get("agent_id") is not None]
        panel += meilleurs[: args.top]
    print(f"  NOUVEAU   = {nom_a}\n  REFERENCE = {nom_b}")
    print(f"  {args.n} paires de parties identiques (même carte, même adversaire), adversaires : {panel}\n")

    stats = {"A": {"pts": 0.0, "V": 0, "j": 0, "inc": 0}, "B": {"pts": 0.0, "V": 0, "j": 0, "inc": 0}}
    paires = []
    a_mieux = b_mieux = egal = 0
    for i in range(args.n):
        adv = [panel[i % len(panel)]]
        try:
            ia, log_a, (ta, pa), err_a = jouer_une(code_a, adv)
            if err_a:
                print(f"  [{i + 1}] NOUVEAU {err_a}")
                continue
            options = log_a.get("game_options")
            ib, log_b, (tb, pb), err_b = jouer_une(code_b, adv, options=options)
            if err_b:
                print(f"  [{i + 1}] REFERENCE {err_b}")
                continue
        except ErreurAPI as e:
            print(f"  [{i + 1}] erreur API : {e}")
            if e.statut in (401, 403):
                break
            continue
        for cle, issue, t, pl in (("A", ia, ta, pa), ("B", ib, tb, pb)):
            if issue in POINTS:
                stats[cle]["pts"] += POINTS[issue]
                stats[cle]["V"] += issue == "V"
                stats[cle]["j"] += 1
            stats[cle]["inc"] += t + pl
        if ia in POINTS and ib in POINTS:
            if POINTS[ia] > POINTS[ib]:
                a_mieux += 1; verdict = "NOUVEAU mieux"
            elif POINTS[ia] < POINTS[ib]:
                b_mieux += 1; verdict = "REFERENCE mieux"
            else:
                egal += 1; verdict = "pareil"
        else:
            verdict = "?"
        alerte = ""
        if ta + pa:
            alerte += f"  !! NOUVEAU timeout/plantage x{ta + pa}"
        if tb + pb:
            alerte += f"  !! REFERENCE timeout/plantage x{tb + pb}"
        paires.append({"adversaire": adv[0], "options": options, "nouveau": ia, "reference": ib,
                       "verdict": verdict, "incidents_nouveau": ta + pa, "incidents_reference": tb + pb,
                       "partie_nouveau": log_a.get("game_id"), "partie_reference": log_b.get("game_id")})
        print(f"  [{i + 1:>2}/{args.n}] contre {adv[0]:>10} [{options or '-'}]  "
              f"NOUVEAU {ia}  REFERENCE {ib}  -> {verdict}{alerte}")

    print("\n  ===== BILAN =====")
    for cle, nom in (("A", "NOUVEAU  "), ("B", "REFERENCE")):
        st = stats[cle]
        if st["j"]:
            bas, haut = wilson(st["pts"], st["j"])
            print(f"  {nom} : {100 * st['pts'] / st['j']:.0f} % de points sur {st['j']} parties "
                  f"(95 % de chances d'être entre {100 * bas:.0f} et {100 * haut:.0f} %), "
                  f"timeouts/plantages : {st['inc']}")
    print(f"  Paires : NOUVEAU mieux {a_mieux} | REFERENCE mieux {b_mieux} | pareil {egal}")
    p_a, p_b = proba_hasard(a_mieux, b_mieux), proba_hasard(b_mieux, a_mieux)

    print("\n  ===== VERDICT =====")
    if stats["A"]["inc"] > 0:
        code, texte = "incidents", "NE PAS SOUMETTRE : le NOUVEAU fait des timeouts ou plante (défaites gratuites)."
    elif a_mieux + b_mieux == 0:
        code, texte = "aucune", "AUCUNE DIFFÉRENCE sur ces parties : soumettre n'apporte rien (et remet le score à l'incertitude)."
    elif p_a < 0.05:
        code, texte = "meilleur", f"NOUVEAU MEILLEUR (risque que ce soit du hasard : {100 * p_a:.1f} %) -> vous pouvez soumettre."
    elif p_b < 0.05:
        code, texte = "moins_bon", f"NOUVEAU MOINS BON (risque que ce soit du hasard : {100 * p_b:.1f} %) -> NE PAS SOUMETTRE."
    else:
        code, texte = "non_prouve", (f"PAS DE DIFFÉRENCE PROUVÉE (risque de hasard : {100 * min(p_a, p_b):.0f} %). "
                                     f"Relancer avec plus de paires (-n), ou ne pas soumettre.")
    print("  " + texte)
    enregistrer("comparaisons", {
        "cible": nom_cible(), "nouveau": nom_a, "reference": nom_b, "panel": panel,
        "empreinte_nouveau": hashlib.sha1(code_a.encode()).hexdigest()[:12],
        "empreinte_reference": hashlib.sha1(code_b.encode()).hexdigest()[:12],
        "stats": stats, "nouveau_mieux": a_mieux, "reference_mieux": b_mieux, "pareil": egal,
        "risque_hasard": min(p_a, p_b), "verdict": code, "texte": texte, "paires": paires})


def cmd_adversaires(args):
    r = requete("GET", chemin_cible() + "/opponents")
    for o in (r.get("opponents") or [])[: args.n]:
        marque = " (BOSS)" if o.get("boss") else (" (MOI)" if o.get("me") else "")
        print(f"  rang {o.get('rank')!s:>5}  agent_id {o.get('agent_id')!s:>10}  {o.get('league')!s:8} {o.get('nickname')}{marque}")


def cmd_soumettre(args):
    if not args.sans_test:
        r = subprocess.run([sys.executable, os.path.join(RACINE, "outils", "tester.py"),
                            "--source", os.path.abspath(args.code),
                            "--limite", str(args.limite), "--limite-premier", str(args.limite_premier)])
        if r.returncode != 0:
            sys.exit("  Soumission ANNULÉE : tester.py a échoué.")
    print(f"\n  Cible : {chemin_cible()}   fichier : {os.path.relpath(args.code, RACINE)}")
    print("  RAPPEL : la soumission ÉCRASE celle de l'équipe, même si elle est moins bonne.")
    # Garde-fou : une soumission annule une promotion en attente.
    confirmation = "OUI"
    try:
        p = requete("GET", chemin_cible() + "/progress")
    except Exception as e:  # sans réponse, on prévient sans bloquer
        p = {}
        print(f"  (état de la promotion inconnu : {e})")
    if p.get("eligible_for_promotion"):
        attente = p.get("next_promotion_in_seconds")
        print("\n  " + "!" * 66)
        print(f"  !!  PROMOTION EN COURS : le bot est au-dessus du boss ({p.get('league')}).")
        if attente is not None:
            print(f"  !!  Prochaine vague de promotion dans {round(attente / 60)} min.")
        print("  !!  Soumettre maintenant ANNULE cette promotion.")
        print("  " + "!" * 66)
        confirmation = "OUI PROMOTION"
    elif p.get("in_progress"):
        print(f"  (matchs de classement en cours : {p.get('percentage', 0)} %, le score n'est pas encore stable)")
    # Garde-fou : gel des 30 dernières minutes (le recalcul final juge la dernière soumission).
    if CIBLE_FORCEE is None and charger_cible().get("type") == "challenges":
        try:
            fin = requete("GET", chemin_cible()).get("end")
            if fin:
                reste = (datetime.datetime.fromisoformat(fin.replace("Z", "+00:00"))
                         - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 60
                if 0 < reste <= 30:
                    print(f"\n  !!  GEL : il reste {reste:.0f} min. Une soumission maintenant n'aura pas ses 100 matchs.")
                    confirmation += " GEL"
        except Exception as e:
            print(f"  (heure de fin inconnue : {e})")
    if input(f"  Tapez {confirmation} pour soumettre : ").strip() != confirmation:
        sys.exit("  Annulé.")
    r = requete("POST", chemin_cible() + "/submissions", {"language": LANGAGE, "code": lire_code(args.code)})
    print(f"  Soumis : submission_id = {r.get('submission_id')}")
    subprocess.run([sys.executable, os.path.join(RACINE, "outils", "sauver.py"),
                    f"{args.message} (soumission {r.get('submission_id')})", "--soumis",
                    "--source", os.path.abspath(args.code)])
    print("  Suivi : python3 outils/cg.py progres --suivre")


def afficher_progres(p):
    boss = p.get("league_boss") or {}
    print(f"  {p.get('percentage', 0)}% des matchs joués | score {p.get('score')} | "
          f"rang {p.get('rank')}/{p.get('total')} | ligue {p.get('league')} "
          f"({p.get('league_rank')}/{p.get('league_total')})"
          + (f" | boss {boss.get('name')} score {boss.get('score')} rang {boss.get('rank')}" if boss else "")
          + (" | PROMOTION POSSIBLE" if p.get("eligible_for_promotion") else ""))


def cmd_progres(args):
    while True:
        p = requete("GET", chemin_cible() + "/progress")
        afficher_progres(p)
        enregistrer_progres(p)
        if not args.suivre or not p.get("in_progress"):
            break
        time.sleep(30)


def cmd_combats(args):
    r = requete("GET", chemin_cible() + "/battles", params={"limit": args.n})
    v = d = 0
    for b in r.get("battles") or []:
        if not b.get("done"):
            continue
        adv = ", ".join(f"{p.get('nickname')}{'(boss)' if p.get('boss') else ''}"
                        for p in b.get("players") or [] if not p.get("me"))
        gagne = b.get("my_position") == 0
        v += gagne
        d += not gagne
        if not gagne or args.tout:
            print(f"  {'V' if gagne else 'D'}  game {b.get('game_id')}  contre {adv}")
    if v + d:
        print(f"  Bilan : {v} victoires / {d} défaites ({100 * v / (v + d):.0f} %)")
    print("  Détail d'une défaite : python3 outils/cg.py log <game_id>")


def cmd_classement(args):
    params = {"limit": args.n}
    if args.pays:
        params["country"] = args.pays
    if args.autour:
        params["around_me"] = "true"
    if args.ligue:
        params["league"] = args.ligue
    r = requete("GET", chemin_cible() + "/leaderboard", params=params)
    for row in r.get("rows") or []:
        marque = "  <== NOUS" if row.get("me") else ""
        print(f"  {row.get('rank')!s:>5} {row.get('score')!s:>8} {row.get('league')!s:8} "
              f"{row.get('country')!s:4} {row.get('language')!s:10} {row.get('nickname')}{marque}")


def cmd_log(args):
    texte = requete("GET", f"/games/{args.game_id}", params={"format": "text"})
    print(texte if isinstance(texte, str) else json.dumps(texte, ensure_ascii=False, indent=1))


def cmd_limites(args):
    c = charger_cible()
    cle = "challenge" if c["type"] == "challenges" else "puzzle"
    print(json.dumps(requete("GET", "/limits", params={cle: c["id"]}), ensure_ascii=False, indent=1))


# =============================================================================
def main():
    ap = argparse.ArgumentParser(description="Client de l'API Agent CodinGame")
    ap.add_argument("--puzzle", help="viser ce puzzle pour cette commande seulement (entraînement)")
    sp = ap.add_subparsers(dest="cmd", required=True)

    sp.add_parser("connexion").set_defaults(f=cmd_connexion)
    sp.add_parser("moi").set_defaults(f=cmd_moi)
    sp.add_parser("defis").set_defaults(f=cmd_defis)
    p = sp.add_parser("cible"); p.add_argument("id"); p.add_argument("--puzzle", action="store_true"); p.set_defaults(f=cmd_cible)
    sp.add_parser("inscription").set_defaults(f=cmd_inscription)
    sp.add_parser("enonce").set_defaults(f=cmd_enonce)

    p = sp.add_parser("test")
    p.add_argument("--adv", nargs="+", help="default | boss | me | agent_id (plusieurs si >2 joueurs)")
    p.add_argument("--seed")
    p.add_argument("--extraire", action="store_true", help="sauver les entrées réelles dans tests/")
    p.add_argument("--code", default=BOT)
    p.set_defaults(f=cmd_test)

    p = sp.add_parser("serie")
    p.add_argument("n", type=int)
    p.add_argument("--adv", nargs="+", help="défaut : me (notre soumission actuelle)")
    p.add_argument("--code", default=BOT)
    p.set_defaults(f=cmd_serie)

    p = sp.add_parser("comparer", help="nouvelle version contre référence, sur les mêmes parties")
    p.add_argument("nouveau", help="fichier de la nouvelle version (ex. bot.cpp)")
    p.add_argument("reference", nargs="?", default=os.path.join(RACINE, "versions", "MEILLEURE.cpp"),
                   help="fichier de référence (défaut : versions/MEILLEURE.cpp)")
    p.add_argument("-n", type=int, default=10, help="nombre de paires (2 parties par paire)")
    p.add_argument("--adv", nargs="+", help="adversaires du panel (défaut : boss)")
    p.add_argument("--top", type=int, default=0, help="ajouter les K meilleurs joueurs au panel")
    p.set_defaults(f=cmd_comparer)

    p = sp.add_parser("adversaires"); p.add_argument("-n", type=int, default=20); p.set_defaults(f=cmd_adversaires)

    p = sp.add_parser("soumettre")
    p.add_argument("message")
    p.add_argument("--code", default=BOT)
    jeu = charger_jeu()
    p.add_argument("--limite", type=float, default=jeu.get("limite_tour_ms") or 50,
                   help="ms par tour pour tester.py (défaut : jeu.json)")
    p.add_argument("--limite-premier", type=float, default=jeu.get("limite_premier_tour_ms") or 1000,
                   help="ms au 1er tour pour tester.py (défaut : jeu.json)")
    p.add_argument("--sans-test", action="store_true")
    p.set_defaults(f=cmd_soumettre)

    p = sp.add_parser("progres"); p.add_argument("--suivre", action="store_true"); p.set_defaults(f=cmd_progres)
    p = sp.add_parser("combats"); p.add_argument("-n", type=int, default=50); p.add_argument("--tout", action="store_true"); p.set_defaults(f=cmd_combats)
    p = sp.add_parser("classement"); p.add_argument("-n", type=int, default=20); p.add_argument("--pays"); p.add_argument("--autour", action="store_true"); p.add_argument("--ligue", help="legend, gold, silver, bronze, wood1, wood2…"); p.set_defaults(f=cmd_classement)
    p = sp.add_parser("log"); p.add_argument("game_id"); p.set_defaults(f=cmd_log)
    sp.add_parser("limites").set_defaults(f=cmd_limites)

    args = ap.parse_args()
    global CIBLE_FORCEE
    if args.puzzle:
        CIBLE_FORCEE = {"type": "puzzles", "id": args.puzzle}
    try:
        args.f(args)
    except ErreurAPI as e:
        sys.exit(f"  Erreur API : {e}")
    except KeyboardInterrupt:
        sys.exit("\n  Interrompu.")


if __name__ == "__main__":
    main()
