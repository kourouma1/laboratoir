// =============================================================================
// ENTRAÎNEMENT - Tron Battle (https://www.codingame.com/multiplayer/bot-programming/tron-battle)
// Le squelette bot.cpp adapté à un vrai jeu : mêmes 8 sections.
// Ce qui a changé par rapport au squelette est signalé par  [ADAPTÉ]
// =============================================================================
#pragma GCC optimize("O3,inline,omit-frame-pointer,unroll-loops")

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;

// =============================================================================
// 1. CONFIGURATION
// =============================================================================
constexpr bool DEBUG = true;
constexpr bool ECHO_ENTREES = false;

constexpr double TEMPS_PREMIER_TOUR_MS = 50.0;   // [ADAPTÉ] limite 100 ms ; 80 puis 65 ms ont causé des timeouts (ralentissements du serveur)
constexpr double TEMPS_TOUR_MS = 50.0;
constexpr int PROFONDEUR_MAX = 40;               // [ADAPTÉ] alpha-beta en approfondissement itératif
constexpr bool CHAMBRES = true;                  // [v8] chambres et cases de passage, à 3 joueurs et plus seulement

// =============================================================================
// 2. OUTILS
// =============================================================================
#define DBG(x) do { if (DEBUG) { cerr << x << endl; } } while (0)

struct Chrono {
    chrono::steady_clock::time_point debut = chrono::steady_clock::now();
    double limite_ms = TEMPS_TOUR_MS;
    void demarrer(double limite) { debut = chrono::steady_clock::now(); limite_ms = limite; }
    double ecoule_ms() const {
        return chrono::duration<double, milli>(chrono::steady_clock::now() - debut).count();
    }
    bool fini() const { return ecoule_ms() >= limite_ms; }
};
Chrono CHRONO;

struct FinDePartie {};

string lireLigne() {
    string ligne;
    if (!getline(cin, ligne)) throw FinDePartie{};
    if (!ligne.empty() && ligne.back() == '\r') ligne.pop_back();
    if (ECHO_ENTREES) cerr << "<<" << ligne << endl;
    return ligne;
}

template <typename... T>
void lireValeurs(T&... valeurs) {
    istringstream flux(lireLigne());
    (flux >> ... >> valeurs);
}

constexpr array<int, 4> DX = {0, 1, 0, -1};
constexpr array<int, 4> DY = {-1, 0, 1, 0};
constexpr array<const char*, 4> NOM_DIR = {"UP", "RIGHT", "DOWN", "LEFT"};   // [ADAPTÉ]

// =============================================================================
// 3. MODÈLE DU JEU                                                     [ADAPTÉ]
// =============================================================================
constexpr int W = 30, H = 20, NB_CASES = W * H, MAX_J = 4;
constexpr int8_t LIBRE = -1;

inline bool dansGrille(int x, int y) { return x >= 0 && x < W && y >= 0 && y < H; }
inline int idx(int x, int y) { return y * W + x; }

struct Etat {
    array<int8_t, NB_CASES> grille;          // -1 = libre, sinon numéro du joueur
    array<int, MAX_J> tx{}, ty{};            // têtes
    array<bool, MAX_J> vivant{};
    int nb = 0;
    Etat() { grille.fill(LIBRE); }
};

// Données gardées d'un tour à l'autre : l'énoncé ne donne que les têtes,
// c'est NOUS qui mémorisons les rubans.
struct Partie {
    int nb = 0, moi = 0;
    Etat memoire;
    array<bool, MAX_J> elimine{};
};
Partie PARTIE;

struct Action { int dir = 0; };

// =============================================================================
// 4. LECTURE DES ENTRÉES                                               [ADAPTÉ]
// =============================================================================
// Pas d'entrée d'initialisation dans Tron : tout arrive à chaque tour.
Etat lireTour(int numero) {
    string premiere = lireLigne();
    CHRONO.demarrer(numero == 0 ? TEMPS_PREMIER_TOUR_MS : TEMPS_TOUR_MS);

    istringstream flux(premiere);
    flux >> PARTIE.nb >> PARTIE.moi;
    if (PARTIE.nb < 1 || PARTIE.nb > MAX_J || PARTIE.moi < 0 || PARTIE.moi >= PARTIE.nb)
        throw runtime_error("entrée N/P invalide : " + premiere);

    Etat& m = PARTIE.memoire;
    m.nb = PARTIE.nb;
    for (int i = 0; i < PARTIE.nb; ++i) {
        int x0, y0, x1, y1;
        lireValeurs(x0, y0, x1, y1);
        if (x0 < 0) {                                    // joueur éliminé : son ruban disparaît
            if (!PARTIE.elimine[i]) {
                for (auto& c : m.grille) if (c == i) c = LIBRE;
                PARTIE.elimine[i] = true;
            }
            m.vivant[i] = false;
            continue;
        }
        m.vivant[i] = true;
        if (dansGrille(x0, y0)) m.grille[idx(x0, y0)] = static_cast<int8_t>(i);
        if (dansGrille(x1, y1)) m.grille[idx(x1, y1)] = static_cast<int8_t>(i);
        m.tx[i] = x1;
        m.ty[i] = y1;
    }
    return m;
}

string formater(const Action& a) { return NOM_DIR[a.dir]; }

// =============================================================================
// 5. RÈGLES DU JEU : actions légales + simulation                      [ADAPTÉ]
// =============================================================================
inline bool coupLegal(const Etat& e, int j, int d) {
    int nx = e.tx[j] + DX[d], ny = e.ty[j] + DY[d];
    return dansGrille(nx, ny) && e.grille[idx(nx, ny)] == LIBRE;
}

// Déplace le joueur j (le coup doit être légal).
inline void jouer(Etat& e, int j, int d) {
    e.tx[j] += DX[d];
    e.ty[j] += DY[d];
    e.grille[idx(e.tx[j], e.ty[j])] = static_cast<int8_t>(j);
}

// =============================================================================
// 6. ÉVALUATION : Voronoi                                              [ADAPTÉ]
// =============================================================================
// [v7] ESPACE UTILE : les chambres et les cases de passage.
// Une « case de passage » (point d'articulation) coupe le territoire en deux quand on la prend :
// on ne peut pas remplir les deux côtés. On découpe donc le territoire en chambres reliées par
// ces cases, et on compte : cases de la chambre où l'on est + la MEILLEURE chambre suivante
// (et non la somme de toutes, comme le Voronoi simple). Un cul-de-sac ne vaut plus rien de plus
// que ce qu'on peut vraiment y remplir.
using Proprio = array<int8_t, NB_CASES>;

namespace chambres {
array<int16_t, NB_CASES> num, bas;
array<uint8_t, NB_CASES> passage, vu;
int compteur;
int8_t joueur;
const Proprio* prop;
const Etat* etat;

inline bool aLui(int n) { return etat->grille[n] == LIBRE && (*prop)[n] == joueur; }

// Tarjan : numéro de visite et plus petit numéro joignable ; marque les cases de passage.
void tarjan(int c, int parent) {
    num[c] = bas[c] = static_cast<int16_t>(++compteur);
    int enfants = 0;
    int x = c % W, y = c / W;
    for (int d = 0; d < 4; ++d) {
        int nx = x + DX[d], ny = y + DY[d];
        if (!dansGrille(nx, ny)) continue;
        int n = idx(nx, ny);
        if (!aLui(n)) continue;
        if (num[n] == 0) {
            ++enfants;
            tarjan(n, c);
            bas[c] = std::min(bas[c], bas[n]);
            if (parent >= 0 && bas[n] >= num[c]) passage[c] = 1;
        } else if (n != parent) {
            bas[c] = std::min(bas[c], num[n]);
        }
    }
    if (parent < 0 && enfants > 1) passage[c] = 1;
}

// Cases remplissables depuis `depart` : sa chambre + la meilleure chambre de sortie.
int explorer(int depart, bool compterDepart) {
    static array<int16_t, NB_CASES> pile;
    int haut = 0, cases = compterDepart ? 1 : 0;
    array<int16_t, 64> sorties;
    int nb_sorties = 0;
    vu[depart] = 1;
    pile[haut++] = static_cast<int16_t>(depart);
    while (haut) {
        int c = pile[--haut];
        int x = c % W, y = c / W;
        for (int d = 0; d < 4; ++d) {
            int nx = x + DX[d], ny = y + DY[d];
            if (!dansGrille(nx, ny)) continue;
            int n = idx(nx, ny);
            if (vu[n] || !aLui(n)) continue;
            vu[n] = 1;
            if (passage[n]) {                     // porte vers une autre chambre : on la garde pour plus tard
                if (nb_sorties < 64) sorties[nb_sorties++] = static_cast<int16_t>(n);
                continue;
            }
            ++cases;
            pile[haut++] = static_cast<int16_t>(n);
        }
    }
    int meilleure = 0;
    for (int k = 0; k < nb_sorties; ++k) meilleure = std::max(meilleure, explorer(sorties[k], true));
    return cases + meilleure;
}
}  // namespace chambres

int espaceUtile(const Etat& e, int j, const Proprio& proprio) {
    using namespace chambres;
    num.fill(0);
    passage.fill(0);
    vu.fill(0);
    compteur = 0;
    joueur = static_cast<int8_t>(j);
    prop = &proprio;
    etat = &e;
    int tete = idx(e.tx[j], e.ty[j]);
    // La tête est occupée : la racine du parcours, ses voisins à lui sont les départs possibles.
    num[tete] = bas[tete] = static_cast<int16_t>(++compteur);
    int x = e.tx[j], y = e.ty[j];
    for (int d = 0; d < 4; ++d) {
        int nx = x + DX[d], ny = y + DY[d];
        if (!dansGrille(nx, ny)) continue;
        int n = idx(nx, ny);
        if (aLui(n) && num[n] == 0) tarjan(n, tete);
    }
    vu[tete] = 1;
    // Depuis la tête, on choisit une direction : la meilleure, pas la somme.
    int meilleure = 0;
    for (int d = 0; d < 4; ++d) {
        int nx = x + DX[d], ny = y + DY[d];
        if (!dansGrille(nx, ny)) continue;
        int n = idx(nx, ny);
        if (vu[n] || !aLui(n)) continue;
        meilleure = std::max(meilleure, explorer(n, true));
    }
    return meilleure;
}

// Parcours en largeur depuis toutes les têtes à la fois : chaque case libre
// appartient au joueur qui l'atteint en premier. Note = mes cases - cases adverses.
int voronoi(const Etat& e, int moi, bool chambres = false) {
    static array<int16_t, NB_CASES> dist;
    static array<int8_t, NB_CASES> proprio;
    static array<int16_t, NB_CASES> file;
    dist.fill(-1);
    int debut = 0, fin = 0;
    for (int j = 0; j < e.nb; ++j) {
        if (!e.vivant[j]) continue;
        int c = idx(e.tx[j], e.ty[j]);
        dist[c] = 0;
        proprio[c] = static_cast<int8_t>(j);
        file[fin++] = static_cast<int16_t>(c);
    }
    array<int, MAX_J> compte{};
    while (debut < fin) {
        int c = file[debut++];
        int x = c % W, y = c / W;
        int8_t p = proprio[c];
        for (int d = 0; d < 4; ++d) {
            int nx = x + DX[d], ny = y + DY[d];
            if (!dansGrille(nx, ny)) continue;
            int n = idx(nx, ny);
            if (e.grille[n] != LIBRE) continue;
            if (dist[n] == -1) {
                dist[n] = static_cast<int16_t>(dist[c] + 1);
                proprio[n] = p;
                file[fin++] = static_cast<int16_t>(n);
                if (p >= 0) compte[p]++;
            } else if (dist[n] == dist[c] + 1 && proprio[n] != p && proprio[n] >= 0 && p >= 0) {
                compte[proprio[n]]--;                    // case disputée : à personne
                proprio[n] = -2;
            }
        }
    }
    int note = 0;
    for (int j = 0; j < e.nb; ++j) {
        if (!e.vivant[j]) continue;
        int espace = chambres ? espaceUtile(e, j, proprio) : compte[j];   // [v8]
        note += (j == moi) ? espace : -espace;
    }
    return note;
}

// =============================================================================
// 7. STRATÉGIE : alpha-beta à 2 joueurs, approfondissement itératif  [ADAPTÉ]
// =============================================================================
constexpr int GAGNE = 100000;

Action actionSecours(const Etat& e) {        // un coup LIBRE, pas un coup au hasard
    for (int d = 0; d < 4; ++d) if (coupLegal(e, PARTIE.moi, d)) return Action{d};
    return Action{0};
}

struct Temps {};                              // levée quand le chrono est épuisé
long long NOEUDS = 0;

// Le joueur `j` doit jouer. moi = PARTIE.moi, adv = l'autre joueur vivant.
int alphabeta(Etat& e, int j, int moi, int adv, int prof, int alpha, int beta) {
    if ((++NOEUDS & 31) == 0 && CHRONO.fini()) throw Temps{};   // vérifier souvent : le serveur a des à-coups
    if (prof == 0) return voronoi(e, moi);

    bool max = (j == moi);
    int suivant = max ? adv : moi;
    int meilleur = max ? -GAGNE * 2 : GAGNE * 2;
    bool aucun = true;
    for (int d = 0; d < 4; ++d) {
        if (!coupLegal(e, j, d)) continue;
        aucun = false;
        int ax = e.tx[j], ay = e.ty[j];
        jouer(e, j, d);
        int v = alphabeta(e, suivant, moi, adv, prof - 1, alpha, beta);
        e.grille[idx(e.tx[j], e.ty[j])] = LIBRE;     // annuler le coup
        e.tx[j] = ax;
        e.ty[j] = ay;
        if (max) { meilleur = std::max(meilleur, v); alpha = std::max(alpha, v); }
        else     { meilleur = std::min(meilleur, v); beta = std::min(beta, v); }
        if (alpha >= beta) break;
    }
    // Bloqué = éliminé. On préfère perdre le plus tard possible / gagner le plus tôt possible.
    if (aucun) return max ? -GAGNE - prof : GAGNE + prof;
    return meilleur;
}

// Plus de 2 joueurs vivants : glouton sur le Voronoi (simple et sûr).
Action strategieGlouton(const Etat& e, bool chambres = CHAMBRES) {
    Action meilleure = actionSecours(e);
    int meilleure_note = -GAGNE * 2;
    for (int d = 0; d < 4; ++d) {
        if (!coupLegal(e, PARTIE.moi, d)) continue;
        Etat s = e;
        jouer(s, PARTIE.moi, d);
        int note = voronoi(s, PARTIE.moi, chambres);   // [v8] plus lent mais plus juste : 1 seul coup à évaluer
        if (note > meilleure_note) { meilleure_note = note; meilleure = Action{d}; }
    }
    return meilleure;
}

// =============================================================================
// 7bis. MODE FIN DE PARTIE                                            [NOUVEAU]
// Quand plus personne ne peut nous atteindre, il ne sert à rien de « combattre » :
// il faut remplir NOTRE zone en gaspillant le moins de cases possible.
// =============================================================================
constexpr int PROFONDEUR_REMPLISSAGE = 200;

// Vrai si aucun adversaire ne peut plus atteindre notre zone.
bool separe(const Etat& e, int moi) {
    static array<uint8_t, NB_CASES> vu;
    static array<int16_t, NB_CASES> file;
    vu.fill(0);
    int debut = 0, fin = 0;
    int c0 = idx(e.tx[moi], e.ty[moi]);
    vu[c0] = 1;
    file[fin++] = static_cast<int16_t>(c0);
    while (debut < fin) {
        int c = file[debut++];
        int x = c % W, y = c / W;
        for (int d = 0; d < 4; ++d) {
            int nx = x + DX[d], ny = y + DY[d];
            if (!dansGrille(nx, ny)) continue;
            int n = idx(nx, ny);
            if (!vu[n] && e.grille[n] == LIBRE) { vu[n] = 1; file[fin++] = static_cast<int16_t>(n); }
        }
    }
    for (int j = 0; j < e.nb; ++j) {
        if (j == moi || !e.vivant[j]) continue;
        for (int d = 0; d < 4; ++d) {
            int nx = e.tx[j] + DX[d], ny = e.ty[j] + DY[d];
            if (dansGrille(nx, ny) && vu[idx(nx, ny)]) return false;   // il touche notre zone
        }
    }
    return true;
}

// Estimation du nombre de cases qu'on peut encore remplir depuis la tête du joueur j.
// Règle du damier : un chemin alterne case noire / case blanche, donc il ne peut pas
// utiliser beaucoup plus de cases d'une couleur que de l'autre.
int estimationRemplissage(const Etat& e, int j) {
    static array<uint8_t, NB_CASES> vu;
    static array<int16_t, NB_CASES> file;
    vu.fill(0);
    array<int, 2> couleur{};
    int debut = 0, fin = 0;
    int c0 = idx(e.tx[j], e.ty[j]);
    vu[c0] = 1;
    file[fin++] = static_cast<int16_t>(c0);
    while (debut < fin) {
        int c = file[debut++];
        int x = c % W, y = c / W;
        for (int d = 0; d < 4; ++d) {
            int nx = x + DX[d], ny = y + DY[d];
            if (!dansGrille(nx, ny)) continue;
            int n = idx(nx, ny);
            if (!vu[n] && e.grille[n] == LIBRE) {
                vu[n] = 1;
                file[fin++] = static_cast<int16_t>(n);
                couleur[(nx + ny) & 1]++;
            }
        }
    }
    int tete = (e.tx[j] + e.ty[j]) & 1;
    int autre = couleur[tete ^ 1], meme = couleur[tete];   // le chemin commence par « autre »
    return autre > meme ? 2 * meme + 1 : 2 * autre;
}

int voisinsLibres(const Etat& e, int x, int y) {
    int n = 0;
    for (int d = 0; d < 4; ++d) {
        int nx = x + DX[d], ny = y + DY[d];
        n += dansGrille(nx, ny) && e.grille[idx(nx, ny)] == LIBRE;
    }
    return n;
}

// Nombre de cases remplies en jouant au mieux pendant `prof` coups, puis estimation.
int dfsRemplissage(Etat& e, int moi, int prof) {
    if ((++NOEUDS & 31) == 0 && CHRONO.fini()) throw Temps{};
    if (prof == 0) return estimationRemplissage(e, moi);
    int meilleur = 0;                                     // bloqué : plus aucune case
    for (int d = 0; d < 4; ++d) {
        if (!coupLegal(e, moi, d)) continue;
        int ax = e.tx[moi], ay = e.ty[moi];
        jouer(e, moi, d);
        meilleur = std::max(meilleur, 1 + dfsRemplissage(e, moi, prof - 1));
        e.grille[idx(e.tx[moi], e.ty[moi])] = LIBRE;
        e.tx[moi] = ax;
        e.ty[moi] = ay;
    }
    return meilleur;
}

Action strategieRemplissage(const Etat& etat) {
    int moi = PARTIE.moi;
    Action meilleure = actionSecours(etat);
    Etat e = etat;
    NOEUDS = 0;
    int prof_finie = 0, note_finie = 0;
    try {
        for (int prof = 1; prof <= PROFONDEUR_REMPLISSAGE; ++prof) {
            int meilleur_coup = -1, meilleure_note = -1, moins_de_voisins = 5;
            for (int d = 0; d < 4; ++d) {
                if (!coupLegal(e, moi, d)) continue;
                int ax = e.tx[moi], ay = e.ty[moi];
                jouer(e, moi, d);
                int note = 1 + dfsRemplissage(e, moi, prof - 1);
                int voisins = voisinsLibres(e, e.tx[moi], e.ty[moi]);
                e.grille[idx(e.tx[moi], e.ty[moi])] = LIBRE;
                e.tx[moi] = ax;
                e.ty[moi] = ay;
                // À égalité, longer les murs (moins de voisins libres) : on ne coupe pas sa zone.
                if (note > meilleure_note || (note == meilleure_note && voisins < moins_de_voisins)) {
                    meilleure_note = note;
                    meilleur_coup = d;
                    moins_de_voisins = voisins;
                }
            }
            if (meilleur_coup < 0) break;
            meilleure = Action{meilleur_coup};
            prof_finie = prof;
            note_finie = meilleure_note;
            if (meilleure_note < prof) break;             // tout a été exploré : résultat exact
        }
    } catch (const Temps&) {
    }
    DBG("  remplissage: profondeur " << prof_finie << " cases " << note_finie << " noeuds " << NOEUDS);
    return meilleure;
}

Action decider(const Etat& etat) {
    int moi = PARTIE.moi;
    vector<int> adversaires;
    for (int j = 0; j < etat.nb; ++j) if (j != moi && etat.vivant[j]) adversaires.push_back(j);
    if (adversaires.empty() || separe(etat, moi)) return strategieRemplissage(etat);   // [NOUVEAU]
    if (adversaires.size() != 1) return strategieGlouton(etat);

    int adv = adversaires[0];
    Action meilleure = strategieGlouton(etat, false);  // réponse prête si le temps manque (rapide, comme v4)
    Etat e = etat;
    NOEUDS = 0;
    int prof_finie = 0, note_finie = 0;
    try {
        for (int prof = 1; prof <= PROFONDEUR_MAX; ++prof) {
            int meilleur_coup = -1, meilleure_note = -GAGNE * 3, alpha = -GAGNE * 3;
            // Essayer d'abord le meilleur coup de l'itération précédente (coupe plus vite).
            array<int, 4> ordre = {meilleure.dir, 0, 1, 2};
            for (int k = 1; k < 4; ++k) ordre[k] = (meilleure.dir + k) % 4;
            for (int d : ordre) {
                if (!coupLegal(e, moi, d)) continue;
                int ax = e.tx[moi], ay = e.ty[moi];
                jouer(e, moi, d);
                int v = alphabeta(e, adv, moi, adv, 2 * prof - 1, alpha, GAGNE * 3);
                e.grille[idx(e.tx[moi], e.ty[moi])] = LIBRE;
                e.tx[moi] = ax;
                e.ty[moi] = ay;
                if (v > meilleure_note) { meilleure_note = v; meilleur_coup = d; }
                alpha = std::max(alpha, v);
            }
            if (meilleur_coup < 0) break;                 // aucun coup légal
            meilleure = Action{meilleur_coup};
            prof_finie = prof;
            note_finie = meilleure_note;
            if (abs(meilleure_note) >= GAGNE) break;      // issue certaine : inutile de chercher plus
        }
    } catch (const Temps&) {
        // la profondeur en cours est incomplète : on garde la dernière terminée
    }
    DBG("  alphabeta: profondeur " << prof_finie << " note " << note_finie << " noeuds " << NOEUDS);
    return meilleure;
}

// =============================================================================
// 8. BOUCLE PRINCIPALE
// =============================================================================
int main() {
    for (int tour = 0;; ++tour) {
        Etat etat;
        try {
            etat = lireTour(tour);
        } catch (const FinDePartie&) {
            break;
        }

        Action action = actionSecours(etat);
        try {
            action = decider(etat);
        } catch (const exception& ex) {
            cerr << "EXCEPTION: " << ex.what() << endl;
        } catch (...) {
            cerr << "EXCEPTION inconnue" << endl;
        }

        cout << formater(action) << endl;
        DBG("[T" << tour << "] " << CHRONO.ecoule_ms() << " ms -> " << formater(action));
    }
    return 0;
}
