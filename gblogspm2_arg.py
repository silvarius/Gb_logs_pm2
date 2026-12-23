#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gblogspm2_arg.py (version interne 0-5)
Traitement et mise en forme des fichiers de logs Gunbot generes par pm2.
Version "serveur" : le script est place directement dans le repertoire
pm2/logs et travaille sur les fichiers de logs presents sur disque.
Version cross-platform : Linux et Windows.
Version "arguments" : toutes les questions posees interactivement par
gblogspm2_ihm.py (cf. gblogspm2_ihm.changelog.md pour son historique, dont
elle derive fonctionnellement a l'identique pour tout ce qui touche au
parsing des logs) sont ici remplacees par des arguments en ligne de
commande, avec des valeurs par defaut adaptees a une execution automatique
(cron) quotidienne sans intervention humaine. Aucune fonction `input()`
dans ce script.

Historique des versions : cf. gblogspm2_arg.changelog.md.

Usage :
  placer ce script dans le repertoire pm2/logs, puis : python3 gblogspm2_arg.py [options]

Options (toutes optionnelles, valeurs par defaut entre crochets) :
  --instances INST1,INST2   Instances pm2 a traiter, separees par des
                             virgules. [all = toutes les instances detectees]
  --mode {daily,precise}    Mode de selection de la periode. [daily]
  --start-date YYYY-MM-DD   Date de debut (mode daily uniquement).
                             [hier]
  --end-date YYYY-MM-DD     Date de fin (mode daily uniquement, incluse).
                             [hier]
  --start "YYYY-MM-DD HH:MM:SS"
                             Date/heure de debut (mode precise uniquement,
                             obligatoire dans ce mode).
  --end "YYYY-MM-DD HH:MM:SS"
                             Date/heure de fin (mode precise uniquement,
                             obligatoire dans ce mode).
  --tf MINUTES               Timeframe de reference, en minutes. [1440]
  --filter {none,first-per-candle}
                             none = conserve tous les cycles ;
                             first-per-candle = ne conserve que le premier
                             cycle apres chaque ouverture de bougie. [none]
  --pairs PAIR1,PAIR2        Paire(s) a conserver par instance, quand
                             plusieurs paires distinctes sont detectees.
                             [all = toutes les paires, un .txt distinct par
                             paire]
  --dir CHEMIN               Repertoire pm2/logs a traiter. [repertoire du
                             script]

Le reste (recherche des fichiers -out par instance, filtrage optionnel au
1er cycle par bougie, separateurs simple/double, suppression des codes
ANSI, ignorance des fichiers -error) est identique a gblogspm2_ihm.py et
decrit plus bas dans les fonctions correspondantes (docstrings conservees
a l'identique quand le comportement est inchange).

Format des balises GBLOG:BEGIN/END (emises par gunmaster trading_engine.js
ou toute strategie custom, cf. "formatage_logs_gunbot.md") : cle=valeur
libre, parsing insensible a l'ordre et au nombre de champs presents sur
la ligne (seul `pair` est requis, `t_ms` optionnel) :

    [GBLOG:BEGIN schema=1 engine=0-2-3 strategy=maret pair=USDC-XRP exchange=hyperliquid mode=production t_ms=1725263842123]
    ...
    [GBLOG:END schema=1 pair=USDC-XRP status=ok duration_ms=857 t_ms=1725263842980]

Les champs additionnels du schema=1 (engine, strategy, exchange, mode,
status, duration_ms) sont lus sans erreur mais ignores : gbLogs continue
de calculer lui-meme duration_ms a partir de la difference des t_ms de
BEGIN/END. Ce parsing reste egalement compatible avec l'ancien format
simple sans champs additionnels (`[GBLOG:BEGIN pair=... t_ms=...]`).

Detection des cycles : le tableau ASCII (inchange, toujours genere par
le coeur de Gunbot) reste la source de verite pour Round/Exchange/Pair/
Strategy/Timestamp. Deux modes, detectes automatiquement round par
round :
  - MODE BALISE : si un tableau est immediatement suivi d'un
    `[GBLOG:BEGIN ...]` (cf. "formatage_logs_gunbot.md" pour le format
    des balises), le corps du cycle est tout ce qui se trouve
    strictement entre ce BEGIN et le END correspondant pour la meme
    paire (recherche par paire, la plus recente ouverture d'abord :
    tolere un entrelacement reel entre plusieurs paires balisees). Les
    lignes situees entre le END d'un round et le tableau suivant ne
    sont rattachees a aucun cycle. Le `t_ms` de BEGIN/END permet de
    calculer la duree reelle de traitement du round, affichee dans
    l'en-tete du cycle en sortie.
  - MODE HERITE : en l'absence de balises, le corps du cycle est tout ce
    qui suit le tableau jusqu'au tableau suivant (pas de mesure de
    duree possible).
  Limite connue : un entrelacement reel entre une paire balisee (cycle
  encore ouvert) et une paire non balisee peut faire attribuer le
  contenu non balise au cycle balise ouvert.

Appariement tableau/BEGIN : les paires d'une instance s'executent en
parallele, plusieurs tableaux peuvent donc preceder leurs balises BEGIN.
Un tableau en attente est garde par paire (d'un fichier au suivant compris)
et rattache au BEGIN de la meme paire. Un BEGIN sans tableau est date par
son t_ms et reprend la version, la place et le Round du dernier cycle de sa
paire (Round #0 a defaut).

Attribution des lignes : les blocs BEGIN/END de paires differentes se
chevauchent. Une ligne va au bloc ouvert de la paire de son tag court, ou de
la paire qu'elle nomme ; une ligne sans indication suit la precedente. Une
ligne hors de tout bloc suit le dernier cycle ferme.

Coherence paire contenu : chaque ligne de contenu portant un tag court
de moteur (ex. `[maret_engine v0-1-15 [ETH]]`) est comparee a la paire du
cycle auquel elle est rattachee. En cas de desaccord, compteur
`content_pair_mismatch` incremente et marqueur
`[GBLOGS:PAIR_MISMATCH round_pair=... content_pair=...]` insere avant la
ligne concernee. Resolution court -> complet : table de correspondance
construite dynamiquement a partir des lignes portant les deux formes a
la fois (ex. `pairName="USDC-ETH"` sur la meme ligne que `[ETH]`) ;
repli sur `<quote_du_cycle>-<tag_court>` si le tag court n'a pas encore
ete vu sous forme complete.

Autres anomalies comptabilisees (sans interrompre le traitement) : les
`END` orphelins (sans `BEGIN` correspondant encore ouvert) ; les `BEGIN`
jamais refermes par un `END` en fin de fichier (round tronque) ; le
compteur `pending_meta_overwritten` (tableau ASCII ecrase par le suivant
sans avoir jamais ete rattache a un cycle).

Statistiques : un bloc d'en-tete commente en tete de chaque .txt, et un
fichier <meme_nom>.stats.json associe dans l'archive zip (nom aligne sur
celui du .txt, pour permettre l'association sans ambiguite cote
consommateur). Ces statistiques sont au niveau de l'instance (agregees
sur tous les fichiers pm2 de l'instance), pas ventilees par paire : si
plusieurs paires sont conservees pour une meme instance, le meme jeu de
compteurs est reporte dans le stats.json de chacune.

Sortie :
  - Une archive .zip deposee dans le meme repertoire (pm2/logs), contenant
    pour chaque instance (ou chaque instance+paire si plusieurs paires
    conservees) un fichier .txt fusionne ET son fichier de stats associe,
    nommes de facon a etre apparies sans ambiguite (meme base de nom) :
      gunbot_logs_<instance>_<date>_<heure_debut>_<heure_fin>.txt
      gunbot_logs_<instance>_<date>_<heure_debut>_<heure_fin>.stats.json
      gunbot_logs_<instance>_<paire>_<date>_<heure_debut>_<heure_fin>.txt
      gunbot_logs_<instance>_<paire>_<date>_<heure_debut>_<heure_fin>.stats.json
  - Chaque cycle balise affiche sa duree de traitement dans son en-tete :
      GB_31.5.7 USDC-XRP@hyperliquid Round #63016 2026/09/05 17:59:33  [duree: 857 ms]
  - Les fichiers sources ne sont ni modifies ni supprimes.
"""

import argparse
import gzip
import os
import platform
import re
import shutil
import sys
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from datetime import time as dtime
import zipfile


# ─────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────

IS_WINDOWS = platform.system() == "Windows"

# Codes d'echappement ANSI (couleurs/fond ajoutes par pm2)
ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')

# Ancienne ligne d'en-tete de cycle des strategies natives (ex : stepgrid).
# Purement redondante avec le tableau : filtree du corps du cycle si elle
# est rencontree, quel que soit le mode (balise ou herite).
LEGACY_HEADER_RE = re.compile(
    r'^GB[_\s]\S+\s+\S+@\S+\s+Round\s+#\d+\s+\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}$'
)

# Balises sentinelles de debut/fin de cycle (cf. formatage_logs_gunbot.md).
# Format cle=valeur libre (schema=1 : engine, strategy, exchange, mode sur
# BEGIN ; status, duration_ms sur END ; pair/t_ms toujours presents). Le
# parsing ci-dessous (GBLOG_LINE_RE + parse_gblog_line) est generique
# vis-a-vis de l'ordre et du nombre de champs presents sur la ligne : seul
# `pair` est requis, le reste est lu sans erreur mais ignore.
GBLOG_LINE_RE = re.compile(r'^\[GBLOG:(?P<kind>BEGIN|END)\s+(?P<body>.+)\]$')
GBLOG_KV_RE = re.compile(r'(?P<key>[A-Za-z_]\w*)=(?P<value>[^\s\]]+)')


def parse_gblog_line(line: str, kind: str) -> dict | None:
    """
    Parse une balise [GBLOG:BEGIN ...] ou [GBLOG:END ...] au format
    cle=valeur libre (cf. commentaire ci-dessus). Retourne un dict des
    champs presents (t_ms converti en int si numerique, sinon None) si la
    ligne correspond au type demande ('BEGIN' ou 'END') et porte un champ
    `pair`, sinon None.
    """
    m = GBLOG_LINE_RE.match(line)
    if not m or m.group("kind") != kind:
        return None
    fields = dict(GBLOG_KV_RE.findall(m.group("body")))
    if "pair" not in fields:
        return None
    t_ms_raw = fields.get("t_ms")
    fields["t_ms"] = int(t_ms_raw) if t_ms_raw is not None and t_ms_raw.isdigit() else None
    return fields

# Tag court de moteur en tete de ligne de contenu, ex :
#   [maret_engine v0-1-15 [ETH]] LOG BRUT gb.data ...
# Capture uniquement le tag court entre crochets internes ; le nom du
# moteur et le numero de version sont ignores (non necessaires ici).
CONTENT_ENGINE_TAG_RE = re.compile(
    r'^\[\S+(?:\s+v\S+)?\s+\[(?P<short>[^\]]+)\]\]'
)

# Forme complete de la paire, quand elle apparait sur la meme ligne que
# le tag court (payload JSON libre emis par le moteur) :
#   pairName="USDC-ETH" ...   ou   "pair":"USDC-ETH"
CONTENT_FULL_PAIR_RE = re.compile(
    r'pairName="(?P<full1>[^"]+)"|"pair":"(?P<full2>[^"]+)"'
)

# Nom de fichier pm2 : <instance>-out__YYYY-MM-DD_HH-MM-SS.log[.gz]
#                  ou  <instance>-error__YYYY-MM-DD_HH-MM-SS.log[.gz]
PM2_FILENAME_RE = re.compile(
    r'^(?P<instance>.+)-(?P<stream>out|error)__'
    r'(?P<ts>\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})\.log(\.gz)?$'
)

# Fichier de log COURANT de pm2 (pas encore archive par logrotate) :
#   <instance>-out.log   (sans horodatage dans le nom)
# Il contient les cycles ecrits depuis la derniere rotation jusqu'a
# maintenant ; il est lu en plus des archives (cf. scan_out_files).
PM2_CURRENT_FILENAME_RE = re.compile(r'^(?P<instance>.+)-out\.log$')

# Horodatage de cycle dans la ligne de donnees du tableau ASCII (UTC), utilise
# pour lire les bornes reelles d'un fichier (cf. file_time_bounds).
TABLE_TS_RE = re.compile(r'│\s*(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})\s*│')
BOUNDS_CHUNK_BYTES = 4 * 1024 * 1024

SEP_SINGLE = "#" * 80
SEP_DOUBLE = "#" * 80 + "\n" + "#" * 80

# Formats de saisie acceptes pour les dates/heures en argument
DATETIME_FORMATS = ["%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S"]
DATE_ONLY_FORMATS = ["%Y-%m-%d", "%d/%m/%Y"]


# ─────────────────────────────────────────────
# UTILITAIRES
# ─────────────────────────────────────────────

def strip_ansi(text: str) -> str:
    """Supprime les codes d'echappement ANSI (couleurs pm2)."""
    return ANSI_RE.sub("", text)


def parse_datetime_input(raw: str, is_end: bool):
    """
    Parse une valeur d'argument en datetime.
    Accepte 'YYYY-MM-DD HH:MM:SS', 'DD/MM/YYYY HH:MM:SS',
    ou une date seule (heure forcee a 00:00:00 pour un debut,
    23:59:59 pour une fin). Retourne None si la saisie est invalide.
    """
    raw = raw.strip()
    if not raw:
        return None
    for fmt in DATETIME_FORMATS:
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    for fmt in DATE_ONLY_FORMATS:
        try:
            d = datetime.strptime(raw, fmt)
            return d.replace(hour=23, minute=59, second=59) if is_end \
                else d.replace(hour=0, minute=0, second=0)
        except ValueError:
            continue
    return "INVALID"


def parse_cycle_timestamp(ts_str: str) -> datetime:
    """Convertit '2026/04/26 19:15:46' en objet datetime (naif, UTC implicite)."""
    return datetime.strptime(ts_str.strip(), "%Y/%m/%d %H:%M:%S")


def candle_open_time(dt: datetime, tf_minutes: int) -> datetime:
    """Retourne l'heure d'ouverture de la bougie dans laquelle tombe dt."""
    total_seconds = int(dt.timestamp())
    tf_seconds = tf_minutes * 60
    candle_start_ts = (total_seconds // tf_seconds) * tf_seconds
    return datetime.fromtimestamp(candle_start_ts, tz=timezone.utc).replace(tzinfo=None)


# ─────────────────────────────────────────────
# DECOUVERTE DES FICHIERS SUR DISQUE
# ─────────────────────────────────────────────

def scan_out_files(directory: str) -> dict[str, list[tuple[datetime, str]]]:
    """
    Parcourt le repertoire et regroupe les fichiers -out par instance :
    archives logrotate (<instance>-out__<date>.log[.gz]) ET fichier de log
    courant (<instance>-out.log). Les fichiers -error sont ignores.
    Retourne { instance: [(cle_de_tri, chemin_complet), ...] } trie par
    cle_de_tri croissante pour chaque instance. cle_de_tri = horodatage du
    nom pour une archive (indicatif uniquement : la periode couverte est lue
    dans le contenu, cf. file_time_bounds) ; datetime.max pour le fichier
    courant, toujours le dernier.
    """
    groups: dict[str, list[tuple[datetime, str]]] = {}
    for fname in os.listdir(directory):
        fpath = os.path.join(directory, fname)
        if not os.path.isfile(fpath):
            continue
        m = PM2_FILENAME_RE.match(fname)
        if m and m.group("stream") == "out":
            instance = m.group("instance")
            ts = datetime.strptime(m.group("ts"), "%Y-%m-%d_%H-%M-%S")
        else:
            m = PM2_CURRENT_FILENAME_RE.match(fname)
            if not m:
                continue
            instance = m.group("instance")
            ts = datetime.max
        groups.setdefault(instance, []).append((ts, fpath))

    for instance in groups:
        groups[instance].sort(key=lambda t: t[0])

    return groups


def snapshot_current_files(directory: str, snapshot_dir: str) -> dict[str, str]:
    """
    Copie chaque fichier courant <instance>-out.log dans snapshot_dir et
    retourne { instance: chemin_de_la_copie }. pm2-logrotate copie ce fichier
    vers une archive puis le vide sur place, a tout moment : le traitement,
    qui le relit pour chaque paire, ne doit lire qu'une copie figee.
    """
    snapshots: dict[str, str] = {}
    for fname in os.listdir(directory):
        m = PM2_CURRENT_FILENAME_RE.match(fname)
        fpath = os.path.join(directory, fname)
        if m and os.path.isfile(fpath):
            snapshots[m.group("instance")] = shutil.copyfile(
                fpath, os.path.join(snapshot_dir, fname)
            )
    return snapshots


def freeze_file(path: str, snapshot_dir: str) -> str:
    """Lien physique de path dans snapshot_dir (copie si le systeme de
    fichiers ne le permet pas) : le contenu reste lisible meme si
    pm2-logrotate supprime l'original."""
    frozen = os.path.join(snapshot_dir, os.path.basename(path))
    try:
        os.link(path, frozen)
    except FileNotFoundError:
        raise
    except OSError:
        shutil.copyfile(path, frozen)
    return frozen


def scan_frozen_out_files(
    directory: str, snapshot_dir: str
) -> dict[str, list[tuple[datetime, str]]]:
    """
    Comme scan_out_files, chaque fichier etant fige dans snapshot_dir :
    copie du fichier courant, lien physique des archives. La copie precede
    la liste des archives : une rotation survenue entre les deux est
    couverte par l'archive (doublons elimines par collect_instance_cycles).
    La retention de pm2-logrotate peut supprimer une archive a tout moment ;
    celle qui disparait avant d'etre figee est ecartee avec un avertissement.
    """
    snapshots = snapshot_current_files(directory, snapshot_dir)
    groups = scan_out_files(directory)
    for instance, files in groups.items():
        frozen = []
        for ts, fpath in files:
            if ts == datetime.max:
                continue
            try:
                frozen.append((ts, freeze_file(fpath, snapshot_dir)))
            except FileNotFoundError:
                print(f"  ! Archive supprimee avant lecture, ecartee : "
                      f"{os.path.basename(fpath)}")
        if instance in snapshots:
            frozen.append((datetime.max, snapshots[instance]))
        groups[instance] = frozen
    return {instance: files for instance, files in groups.items() if files}


def file_time_bounds(filepath: str) -> tuple[datetime, datetime] | None:
    """
    Retourne (premier, dernier) horodatage de cycle (UTC, lu dans les
    tableaux ASCII) reellement presents dans le fichier, ou None si aucun
    cycle. Seul le contenu fait foi : ni le nom du fichier ni sa date de
    modification (heure locale, modifiable) ne sont utilises. Pour un
    fichier non compresse, seuls le debut et la fin sont lus (par blocs
    de BOUNDS_CHUNK_BYTES, elargis a tout le fichier si besoin).
    """
    def _find(text: str, last: bool) -> datetime | None:
        found = TABLE_TS_RE.findall(strip_ansi(text))
        if not found:
            return None
        return parse_cycle_timestamp(found[-1] if last else found[0])

    if filepath.endswith(".gz"):
        text = read_file_text(filepath)
        first, last = _find(text, False), _find(text, True)
    else:
        size = os.path.getsize(filepath)
        with open(filepath, "rb") as f:
            head = f.read(BOUNDS_CHUNK_BYTES)
            first = _find(head.decode("utf-8", errors="replace"), False)
            f.seek(max(0, size - BOUNDS_CHUNK_BYTES))
            tail = f.read()
            last = _find(tail.decode("utf-8", errors="replace"), True)
        if first is None or last is None:
            text = read_file_text(filepath)
            first, last = _find(text, False), _find(text, True)
    if first is None or last is None:
        return None
    return first, last


def select_files_by_bounds(
    files: list[tuple[datetime, str]], start: datetime, end: datetime
) -> list[tuple[datetime, str]]:
    """
    Selectionne les fichiers (archives + fichier courant) dont la periode
    reellement couverte [premier cycle, dernier cycle], lue dans leur
    contenu, chevauche [start, end] (UTC, comme les cycles). Remplace la
    selection par horodatage de nom de fichier (select_files_daily /
    select_files_in_range), qui ignorait le fichier courant et supposait
    une signification du nom non garantie.
    """
    selected = []
    for ts, fpath in files:
        bounds = file_time_bounds(fpath)
        if bounds is None:
            continue
        first, last = bounds
        if first <= end and last >= start:
            selected.append((ts, fpath))
    selected.sort(key=lambda t: t[0])
    return selected


def read_file_text(filepath: str) -> str:
    """Lit un fichier de log (decompresse .gz si besoin) en texte UTF-8."""
    if filepath.endswith(".gz"):
        with gzip.open(filepath, "rb") as f:
            raw_bytes = f.read()
    else:
        with open(filepath, "rb") as f:
            raw_bytes = f.read()
    return raw_bytes.decode("utf-8", errors="replace")


# ─────────────────────────────────────────────
# PARSING DES CYCLES (tableau ASCII + balises GBLOG:BEGIN/END)
# ─────────────────────────────────────────────

def _is_table_top(line: str) -> bool:
    s = line.strip()
    return s.startswith("┌") and s.endswith("┐")


def _is_table_bottom(line: str) -> bool:
    s = line.strip()
    return s.startswith("└") and s.endswith("┘")


def extract_cycle_metadata(data_row: str) -> dict | None:
    """
    Extrait les informations de cycle (version, round, exchange, pair,
    strategy, timestamp) a partir de la 2e ligne de donnees du tableau
    ASCII (celle qui suit la ligne d'en-tetes de colonnes) :

      │                   │ GB 31.5.7  │ 63016 │ hyperliquid │ USDC-XRP │ custom/custom │ 2026/09/05 17:59:33 │

    Colonnes attendues, dans l'ordre : (label, Version, Round, Exchange,
    Pair, Strategy, Timestamp). Retourne None si la ligne ne matche pas la
    structure attendue (tableau malforme/tronque).
    """
    cells = [c.strip() for c in data_row.strip().strip("│").split("│")]
    if len(cells) != 7:
        return None
    _, version, round_s, exchange, pair, strategy, ts_s = cells
    try:
        timestamp = parse_cycle_timestamp(ts_s)
    except ValueError:
        return None
    version_num = version.replace("GB", "").strip()
    header = f"GB_{version_num} {pair}@{exchange} Round #{round_s} {ts_s}"
    return {
        "header": header,
        "timestamp": timestamp,
        "round": round_s,
        "exchange": exchange,
        "pair": pair,
        "strategy": strategy,
        "raw_key": data_row.strip(),
    }


def resolve_content_pair(
    short: str, short_pair_map: dict[str, str], cycle_pair: str | None
) -> tuple[str | None, bool]:
    """
    Resout un tag court de moteur (ex. "ETH") en paire complete.

    Retourne (paire_resolue, est_reconstruite) :
      - si le tag court a deja ete observe sous forme complete (via une
        ligne portant les deux a la fois) -> paire connue, est_reconstruite=False ;
      - sinon, si la paire du cycle courant est disponible et suit le
        format "QUOTE-BASE" -> reconstruction "<quote_du_cycle>-<short>",
        est_reconstruite=True (best-effort, non confirme par une donnee
        reellement observee) ;
      - sinon -> (None, False) : aucune comparaison possible.
    """
    known = short_pair_map.get(short)
    if known is not None:
        return known, False
    if cycle_pair and "-" in cycle_pair:
        quote = cycle_pair.split("-")[0]
        return f"{quote}-{short}", True
    return None, False


def meta_without_table(begin_fields: dict, last: dict | None) -> dict:
    """
    En-tete d'un cycle dont le tableau manque : date par le t_ms du BEGIN,
    le reste repris du dernier tableau de la paire (le scan attend un Round
    qui ne recule pas).
    """
    pair, t_ms = begin_fields["pair"], begin_fields["t_ms"]
    version = last["header"].split(" ", 1)[0] if last else "GB_?"
    exchange = last["exchange"] if last else begin_fields.get("exchange", "?")
    round_s = last["round"] if last else "0"
    timestamp = None
    header = ""
    if t_ms is not None:
        timestamp = datetime.fromtimestamp(t_ms // 1000, timezone.utc).replace(tzinfo=None)
        header = (f"{version} {pair}@{exchange} Round #{round_s} "
                  f"{timestamp:%Y/%m/%d %H:%M:%S}")
    return {
        "header": header,
        "timestamp": timestamp,
        "round": round_s,
        "exchange": exchange,
        "pair": pair,
        "strategy": last["strategy"] if last else None,
        "raw_key": f"GBLOG_BEGIN:{pair}:{t_ms}",
    }


def parse_cycles(
    text: str, short_pair_map: dict[str, str] | None = None, source_label: str = "",
    keep_body: bool = True, pair_filter: set[str] | None = None,
    table_state: dict | None = None,
) -> tuple[list[dict], dict[str, int], dict[str, str]]:
    """
    Decoupe le texte brut (deja nettoye des codes ANSI) en liste de cycles.

    keep_body : si False, le corps (lignes de contenu) n'est jamais stocke
    en memoire pour aucun cycle - utilise pour une passe "metadonnees
    seules" (timestamp/pair/raw_key/stats), peu couteuse en RAM, qui sert
    a determiner les paires presentes avant de choisir lesquelles conserver
    (cf. collect_instance_cycles et main()).

    pair_filter : si fourni, seuls les cycles dont la paire (corrigee le
    cas echeant par le BEGIN, cf. plus bas) appartient a cet ensemble sont
    conserves dans la liste `cycles` retournee, et seul leur corps est
    stocke (si keep_body) ; les cycles des autres paires sont entierement
    ignores (jamais accumules en memoire). Utilise pour la passe reelle
    de rendu, executee une fois par paire retenue, afin que le pic memoire
    reste borne a une seule paire a la fois plutot qu'a la totalite de
    l'instance.

    Mode hybride, round par round :
      - si le tableau est immediatement suivi d'un [GBLOG:BEGIN ...],
        le corps du cycle est tout ce qui se trouve entre ce BEGIN et le
        END correspondant (recherche par paire, la plus recente ouverture
        d'abord - tolere un entrelacement reel entre plusieurs paires
        balisees) ;
      - sinon, mode herite : le corps du cycle est tout ce qui suit le
        tableau jusqu'au tableau suivant.

    Chaque cycle : { header, timestamp, round, exchange, pair, strategy,
                     raw_key, body, duration_ms }
    duration_ms vaut None pour les cycles traites en mode herite (pas de
    balise -> pas de mesure de duree possible).

    short_pair_map : table de correspondance {tag_court: paire_complete}
    a reutiliser/enrichir d'un fichier a l'autre de la meme instance
    (voir collect_instance_cycles). Un nouveau dict est cree si omis.

    table_state : tableaux en attente de leur BEGIN ("pending") et dernier
    tableau rattache ("last"), par paire balisee ; a reutiliser d'un fichier
    a l'autre. Un nouveau dict est cree si omis. Les paires sans balise
    BEGIN dans `text` restent en mode herite.

    Retourne (cycles, stats, short_pair_map) ou stats comptabilise :
      tag_mode, legacy_mode      : nombre de cycles produits dans chaque mode
      content_pair_mismatch      : ligne de contenu en desaccord avec la
                                    paire du cycle auquel elle est rattachee
      pending_meta_overwritten   : tableau ecrase sans jamais avoir ete
                                    rattache a un cycle
      orphan_end                 : balise END sans BEGIN ouvert correspondant
      unclosed_begin             : balise BEGIN jamais refermee (fin de fichier)
    """
    lines = text.splitlines()
    n = len(lines)
    cycles: list[dict] = []
    stats = {
        "tag_mode": 0, "legacy_mode": 0,
        "content_pair_mismatch": 0,
        "pending_meta_overwritten": 0,
        "orphan_end": 0, "unclosed_begin": 0,
    }
    if table_state is None:
        table_state = {"pending": {}, "last": {}}
    pending_tables: dict[str, dict] = table_state["pending"]
    last_tables: dict[str, dict] = table_state["last"]
    tagged_pairs: set[str] = set()
    for line in lines:
        if "[GBLOG:BEGIN" in line:
            fields = parse_gblog_line(line.strip(), "BEGIN")
            if fields is not None:
                tagged_pairs.add(fields["pair"])

    if short_pair_map is None:
        short_pair_map = {}

    def _keep_pair(pair: str | None) -> bool:
        return pair_filter is None or pair in pair_filter

    def _should_store_body(pair: str | None) -> bool:
        return keep_body and _keep_pair(pair)

    in_table = False
    pending_meta: dict | None = None       # meta du tableau qui vient d'etre lu
    legacy_meta: dict | None = None        # round herite en cours (sans balises)
    legacy_body: list[str] = []
    open_tag_cycles: list[dict] = []       # pile des cycles balises actuellement ouverts
    last_owner: dict | None = None         # cycle balise de la ligne precedente
    last_closed_body: list[str] | None = None  # corps du dernier cycle ferme

    i = 0
    while i < n:
        raw_line = lines[i].rstrip("\r")

        if not in_table and _is_table_top(raw_line):
            # Un round herite en cours (sans balises) se termine forcement
            # au prochain tableau : on le cloture ici.
            if legacy_meta is not None:
                if _keep_pair(legacy_meta["pair"]):
                    cycles.append({**legacy_meta, "body": legacy_body, "duration_ms": None})
                    stats["legacy_mode"] += 1
                legacy_meta = None
                legacy_body = []
            elif pending_meta is not None:
                # Un tableau precedent n'a jamais ete rattache a un cycle
                # (ni BEGIN, ni contenu ne l'ayant bascule en mode herite)
                # avant l'apparition de ce nouveau tableau -> perte silencieuse.
                stats["pending_meta_overwritten"] += 1

            pending_meta = extract_cycle_metadata(lines[i + 3].rstrip("\r")) if i + 3 < n else None
            if pending_meta is not None and pending_meta["pair"] in tagged_pairs:
                if pending_meta["pair"] in pending_tables:
                    stats["pending_meta_overwritten"] += 1
                pending_tables[pending_meta["pair"]] = pending_meta
                pending_meta = None
            in_table = True
            i += 1
            continue

        if in_table:
            if _is_table_bottom(raw_line):
                in_table = False
            i += 1
            continue

        stripped = raw_line.strip()

        begin_fields = parse_gblog_line(stripped, "BEGIN")
        if begin_fields is not None:
            pair = begin_fields["pair"]
            t_ms = begin_fields["t_ms"]
            meta = pending_tables.pop(pair, None)
            if meta is not None:
                last_tables[pair] = meta
            else:
                meta = meta_without_table(begin_fields, last_tables.get(pair))
            last_owner = {"meta": meta, "pair": pair, "t_begin": t_ms, "body": []}
            open_tag_cycles.append(last_owner)
            i += 1
            continue

        end_fields = parse_gblog_line(stripped, "END")
        if end_fields is not None:
            pair = end_fields["pair"]
            t_ms = end_fields["t_ms"]
            match_idx = None
            for k in range(len(open_tag_cycles) - 1, -1, -1):
                if open_tag_cycles[k]["pair"] == pair:
                    match_idx = k
                    break
            if match_idx is None:
                stats["orphan_end"] += 1
                i += 1
                continue
            oc = open_tag_cycles.pop(match_idx)
            if oc is last_owner:
                last_owner = None
            last_closed_body = None
            duration_ms = (t_ms - oc["t_begin"]) if (t_ms is not None and oc["t_begin"] is not None) else None
            if oc["meta"].get("timestamp") is not None and _keep_pair(oc["pair"]):
                cycles.append({**oc["meta"], "body": oc["body"], "duration_ms": duration_ms})
                if keep_body:
                    last_closed_body = oc["body"]
                stats["tag_mode"] += 1
            i += 1
            continue

        # Ligne de contenu normale (ni tableau, ni balise)
        content_line = None if LEGACY_HEADER_RE.match(stripped) else raw_line
        if content_line is not None:
            # Mise a jour opportuniste de la table court -> complet, et
            # verification de coherence avec le cycle cible (balise ou
            # herite), quel que soit le mode d'attribution retenu ensuite.
            m_tag = CONTENT_ENGINE_TAG_RE.match(stripped)
            owner = None
            if open_tag_cycles and not m_tag and stripped.startswith("["):
                owner = next((c for c in reversed(open_tag_cycles)
                              if c["pair"] in stripped), None)
            if m_tag:
                short = m_tag.group("short")
                m_full = CONTENT_FULL_PAIR_RE.search(stripped)
                if m_full:
                    short_pair_map[short] = m_full.group("full1") or m_full.group("full2")

                target_pair = None
                if open_tag_cycles:
                    wanted, _ = resolve_content_pair(
                        short, short_pair_map, open_tag_cycles[-1]["pair"]
                    )
                    owner = next((c for c in reversed(open_tag_cycles)
                                  if c["pair"] == wanted), None)
                    target_pair = (owner or open_tag_cycles[-1])["pair"]
                elif legacy_meta is not None:
                    target_pair = legacy_meta.get("pair")
                elif pending_meta is not None:
                    target_pair = pending_meta.get("pair")

                if target_pair is not None:
                    resolved, _ = resolve_content_pair(short, short_pair_map, target_pair)
                    if resolved is not None and resolved != target_pair:
                        stats["content_pair_mismatch"] += 1
                        marker = (
                            f"[GBLOGS:PAIR_MISMATCH round_pair={target_pair} "
                            f"content_pair={resolved}]"
                        )
                        content_line = marker + "\n" + content_line

            if open_tag_cycles:
                if owner is None:
                    owner = last_owner or open_tag_cycles[-1]
                last_owner = owner
                # Le corps n'est stocke que pour les paires retenues.
                if _should_store_body(owner["pair"]):
                    owner["body"].append(content_line)
            elif pending_meta is not None:
                # Premiere ligne de contenu apres un tableau non suivi
                # d'un BEGIN -> repli mode herite pour ce round.
                legacy_meta = pending_meta
                pending_meta = None
                legacy_body = [content_line] if _should_store_body(legacy_meta["pair"]) else []
            elif legacy_meta is not None:
                if _should_store_body(legacy_meta["pair"]):
                    legacy_body.append(content_line)
            elif last_closed_body is not None:
                last_closed_body.append(content_line)
            # sinon : ligne orpheline (avant le premier tableau, ou entre
            # un END et le tableau suivant) -> ignoree, cf. docstring.
        i += 1

    # Fin de fichier : round herite encore ouvert -> on le cloture.
    if legacy_meta is not None and _keep_pair(legacy_meta["pair"]):
        cycles.append({**legacy_meta, "body": legacy_body, "duration_ms": None})
        stats["legacy_mode"] += 1

    # Balises BEGIN jamais refermees (fichier tronque) -> rejetees.
    stats["unclosed_begin"] += len(open_tag_cycles)

    return cycles, stats, short_pair_map


def collect_instance_cycles(
    filepaths: list[str], keep_body: bool = True, pair_filter: set[str] | None = None,
) -> tuple[list[dict], dict[str, int]]:
    """
    Lit tous les fichiers -out selectionnes pour une instance, les nettoie,
    les decoupe en cycles, fusionne le tout et trie chronologiquement.
    Deduplique les cycles identiques (meme ligne de donnees de tableau,
    ou meme cle synthetique si tableau indisponible) pouvant apparaitre a
    la frontiere entre deux fichiers issus d'une rotation pm2.

    La table court->complet (short_pair_map) est partagee et enrichie au
    fil des fichiers traites pour une meme instance, pour beneficier d'une
    correspondance deja etablie sur un fichier precedent (rotation pm2).

    keep_body / pair_filter : passes tels quels a parse_cycles (cf. sa
    docstring) - permettent d'appeler cette fonction soit en passe legere
    "metadonnees seules" (toutes paires, sans corps), soit en passe reelle
    filtree sur une seule paire (avec corps).
    """
    all_cycles: list[dict] = []
    total_stats = {
        "tag_mode": 0, "legacy_mode": 0,
        "content_pair_mismatch": 0,
        "pending_meta_overwritten": 0,
        "orphan_end": 0, "unclosed_begin": 0,
    }
    short_pair_map: dict[str, str] = {}
    table_state: dict = {"pending": {}, "last": {}}
    for filepath in filepaths:
        text = read_file_text(filepath)
        text = strip_ansi(text)
        cycles, stats, short_pair_map = parse_cycles(
            text, short_pair_map=short_pair_map, source_label=os.path.basename(filepath),
            keep_body=keep_body, pair_filter=pair_filter, table_state=table_state,
        )
        all_cycles.extend(cycles)
        for k in total_stats:
            total_stats[k] += stats[k]

    all_cycles = [c for c in all_cycles if c.get("timestamp") is not None]
    all_cycles.sort(key=lambda c: c["timestamp"])

    deduped: list[dict] = []
    seen_keys: set[str] = set()
    for cycle in all_cycles:
        if cycle["raw_key"] in seen_keys:
            continue
        seen_keys.add(cycle["raw_key"])
        deduped.append(cycle)

    return deduped, total_stats


# ─────────────────────────────────────────────
# FILTRAGE
# ─────────────────────────────────────────────

def filter_cycles_by_candle(cycles: list[dict], tf_minutes: int) -> list[dict]:
    """
    Ne conserve que le premier cycle de chaque tranche de bougie
    (celui dont le timestamp depasse pour la premiere fois l'ouverture de la bougie).
    """
    seen: set = set()
    kept = []
    for cycle in cycles:
        key = candle_open_time(cycle["timestamp"], tf_minutes)
        if key not in seen:
            seen.add(key)
            kept.append(cycle)
    return kept


# ─────────────────────────────────────────────
# FORMATAGE DE LA SORTIE
# ─────────────────────────────────────────────

def build_stats_header(
    instance: str, pair_suffix: str | None, start_dt: datetime, end_dt: datetime,
    stats: dict[str, int], n_cycles: int
) -> str:
    """
    Bloc d'en-tete commente, place en tete du .txt de sortie. Format libre
    mais reconnaissable, sans intersection avec les regex du parser de
    niveau 2 (ENTREE/SORTIE/CB_SUMMARY/en-tete de round).
    """
    lines = [
        SEP_SINGLE,
        "# gbLogs stats (gblogspm2_arg)",
        f"# instance={instance} pair={pair_suffix or '(toutes, fichier non separe par paire)'}",
        f"# periode={start_dt.strftime('%Y-%m-%d %H:%M:%S')} -> {end_dt.strftime('%Y-%m-%d %H:%M:%S')}",
        f"# cycles={n_cycles}",
        "# " + " ".join(f"{k}={v}" for k, v in stats.items()),
        SEP_SINGLE,
    ]
    return "\n".join(lines) + "\n\n"


def build_stats_json(
    instance: str, pair_suffix: str | None, start_dt: datetime, end_dt: datetime,
    stats: dict[str, int], n_cycles: int
) -> str:
    """Serialise les memes informations que build_stats_header, en JSON."""
    import json
    payload = {
        "instance": instance,
        "pair": pair_suffix,
        "periode_debut": start_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "periode_fin": end_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "cycles": n_cycles,
        "stats": stats,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def format_output(cycles: list[dict], tf_minutes: int, stats_header: str = "") -> str:
    """
    Construit le texte final a partir de la liste de cycles a afficher.
    sep = SEP_DOUBLE pour le premier cycle de chaque bougie, SEP_SINGLE sinon.
    Le corps de chaque cycle ne contient deja plus le tableau ASCII (jamais
    copie par parse_cycles) : pas de filtrage supplementaire necessaire ici.
    La duree de traitement (mode balise uniquement) est ajoutee en fin
    d'en-tete quand elle est disponible.
    """
    first_of_candle: set = set()
    seen: set = set()
    for c in cycles:
        key = candle_open_time(c["timestamp"], tf_minutes)
        if key not in seen:
            seen.add(key)
            first_of_candle.add(c["timestamp"])

    parts = []
    for cycle in cycles:
        sep = SEP_DOUBLE if cycle["timestamp"] in first_of_candle else SEP_SINGLE

        body = list(cycle["body"])
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()

        header = cycle["header"]
        if cycle.get("duration_ms") is not None:
            header += f"  [duree: {cycle['duration_ms']} ms]"

        block = sep + "\n" + header + "\n" + sep + "\n" + "\n".join(body)
        parts.append(block)

    return stats_header + "\n\n".join(parts) + "\n"


def build_output_filename(instance: str, cycles: list[dict], pair_suffix: str | None = None) -> str:
    """
    Construit le nom de fichier de sortie :
      gunbot_logs_<instance>_<date>_<heure_debut>_<heure_fin>.txt
      gunbot_logs_<instance>_<paire>_<date>_<heure_debut>_<heure_fin>.txt
    date/heures = periode couverte par les cycles reellement trouves
    (avant filtrage eventuel par bougie). pair_suffix n'est ajoute que
    lorsque plusieurs paires distinctes sont conservees pour l'instance.
    """
    start_dt = cycles[0]["timestamp"]
    end_dt = cycles[-1]["timestamp"]
    date_str = start_dt.strftime("%Y-%m-%d")
    start_str = start_dt.strftime("%H%M%S")
    end_str = end_dt.strftime("%H%M%S")
    if pair_suffix:
        return f"gunbot_logs_{instance}_{pair_suffix}_{date_str}_{start_str}_{end_str}.txt"
    return f"gunbot_logs_{instance}_{date_str}_{start_str}_{end_str}.txt"


# ─────────────────────────────────────────────
# ARGUMENTS EN LIGNE DE COMMANDE
# ─────────────────────────────────────────────

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """
    Remplace les questions interactives de gblogspm2_ihm.py par des
    arguments en ligne de commande. Toutes les valeurs par defaut sont
    choisies pour permettre une execution non-interactive (cron) sans
    aucun argument : instances=all, mode=daily, periode=hier, tf=1440,
    filter=none, pairs=all (cf. gblogspm2_arg.changelog.md [0-1] pour la
    justification de ces choix).
    """
    parser = argparse.ArgumentParser(
        description="Traitement et mise en forme des logs Gunbot pm2 (version arguments, pour automatisation)."
    )
    parser.add_argument(
        "--instances", default="all",
        help="Instances pm2 a traiter, separees par des virgules. 'all' = toutes les instances detectees. [all]"
    )
    parser.add_argument(
        "--mode", choices=["daily", "precise"], default="daily",
        help="Mode de selection de la periode : 'daily' (journees completes, fichiers 00:00:00 pm2) "
             "ou 'precise' (bornes date+heure quelconques). [daily]"
    )
    parser.add_argument(
        "--start-date", default=None,
        help="Date de debut, mode daily uniquement (YYYY-MM-DD ou DD/MM/YYYY). [hier]"
    )
    parser.add_argument(
        "--end-date", default=None,
        help="Date de fin (incluse), mode daily uniquement (YYYY-MM-DD ou DD/MM/YYYY). [hier]"
    )
    parser.add_argument(
        "--start", default=None,
        help="Date/heure de debut, mode precise uniquement (obligatoire dans ce mode). "
             "Formats acceptes : 'YYYY-MM-DD HH:MM:SS', 'DD/MM/YYYY HH:MM:SS', ou date seule."
    )
    parser.add_argument(
        "--end", default=None,
        help="Date/heure de fin, mode precise uniquement (obligatoire dans ce mode). Memes formats que --start."
    )
    parser.add_argument(
        "--tf", type=int, default=1440,
        help="Timeframe de reference, en minutes (entier positif). [1440]"
    )
    parser.add_argument(
        "--filter", choices=["none", "first-per-candle"], default="none",
        help="'none' = conserve tous les cycles ; 'first-per-candle' = ne conserve que le premier "
             "cycle apres chaque ouverture de bougie. [none]"
    )
    parser.add_argument(
        "--pairs", default="all",
        help="Paire(s) a conserver par instance quand plusieurs paires distinctes sont detectees, "
             "separees par des virgules. 'all' = toutes les paires (un .txt distinct par paire). [all]"
    )
    parser.add_argument(
        "--dir", default=None,
        help="Repertoire pm2/logs a traiter. [repertoire du script]"
    )
    return parser.parse_args(argv)


def resolve_period(args: argparse.Namespace) -> tuple[bool, datetime, datetime]:
    """
    Determine (daily_mode, start_dt, end_dt) a partir des arguments,
    equivalent argument-only de ask_processing_mode/ask_daily_range/
    ask_precise_range de gblogspm2_ihm.py. Erreur fatale (sys.exit) si les
    arguments fournis sont invalides ou incoherents avec le mode choisi.
    """
    yesterday = (datetime.now() - timedelta(days=1)).date()

    if args.mode == "daily":
        if args.start is not None or args.end is not None:
            sys.exit("Erreur : --start/--end ne s'appliquent qu'au mode precise (--mode precise).")

        if args.start_date is None:
            start_date = yesterday
        else:
            parsed = parse_datetime_input(args.start_date, is_end=False)
            if parsed in (None, "INVALID"):
                sys.exit(f"Erreur : --start-date invalide : {args.start_date!r}")
            start_date = parsed.date()

        if args.end_date is None:
            end_date = yesterday
        else:
            parsed = parse_datetime_input(args.end_date, is_end=True)
            if parsed in (None, "INVALID"):
                sys.exit(f"Erreur : --end-date invalide : {args.end_date!r}")
            end_date = parsed.date()

        if end_date < start_date:
            sys.exit("Erreur : --end-date doit etre posterieure ou egale a --start-date.")

        start_dt = datetime.combine(start_date, dtime(0, 0, 0))
        end_dt = datetime.combine(end_date, dtime(23, 59, 59))
        return True, start_dt, end_dt

    # mode == "precise"
    if args.start_date is not None or args.end_date is not None:
        sys.exit("Erreur : --start-date/--end-date ne s'appliquent qu'au mode daily (--mode daily).")
    if args.start is None or args.end is None:
        sys.exit("Erreur : --start et --end sont obligatoires en mode precise (--mode precise).")

    start_dt = parse_datetime_input(args.start, is_end=False)
    if start_dt in (None, "INVALID"):
        sys.exit(f"Erreur : --start invalide : {args.start!r}")
    end_dt = parse_datetime_input(args.end, is_end=True)
    if end_dt in (None, "INVALID"):
        sys.exit(f"Erreur : --end invalide : {args.end!r}")
    if end_dt < start_dt:
        sys.exit("Erreur : --end doit etre posterieure ou egale a --start.")

    return False, start_dt, end_dt


# ─────────────────────────────────────────────
# POINT D'ENTREE
# ─────────────────────────────────────────────

def main() -> None:
    args = parse_args()
    script_dir = args.dir if args.dir else os.path.dirname(os.path.abspath(__file__))
    # Dossier des fichiers figes, sur le meme systeme de fichiers que les logs
    # (liens physiques) ; supprime en sortie, erreur comprise.
    with tempfile.TemporaryDirectory(prefix=".gblogspm2_", dir=script_dir) as snapshot_dir:
        process(args, script_dir, snapshot_dir)


def process(args, script_dir: str, snapshot_dir: str) -> None:

    print("=" * 60)
    print("  Gunbot Log Processor (pm2 / serveur / arguments)")
    print(f"  OS detecte : {'Windows' if IS_WINDOWS else platform.system()}")
    print(f"  Repertoire : {script_dir}")
    print("=" * 60)

    if args.tf <= 0:
        sys.exit(f"Erreur : --tf doit etre un entier positif (recu : {args.tf}).")
    tf_minutes = args.tf
    filter_mode = args.filter == "first-per-candle"

    # 1. Scanner le repertoire pour trouver les fichiers -out par instance
    groups = scan_frozen_out_files(script_dir, snapshot_dir)
    if not groups:
        print("\nX Aucun fichier '<instance>-out__...log' trouve dans le repertoire.")
        sys.exit(1)

    all_instances = sorted(groups.keys())
    print(f"\nInstance(s) detectee(s) : {', '.join(all_instances)}")
    for instance in all_instances:
        print(f"  - {instance} : {len(groups[instance])} fichier(s) au total")

    # 2. Selection des instances a traiter ('all' par defaut)
    if args.instances.strip().lower() == "all":
        instances = all_instances
    else:
        requested = {x.strip() for x in args.instances.split(",") if x.strip()}
        unknown = requested - set(all_instances)
        if unknown:
            sys.exit(f"Erreur : instance(s) inconnue(s) dans --instances : {', '.join(sorted(unknown))}")
        instances = [i for i in all_instances if i in requested]

    # 3. Mode de selection de periode (choix explicite) puis bornes
    daily_mode, start_dt, end_dt = resolve_period(args)
    print(f"\nPeriode retenue : {start_dt.strftime('%Y-%m-%d %H:%M:%S')} "
          f"-> {end_dt.strftime('%Y-%m-%d %H:%M:%S')}")
    if daily_mode:
        print("  Mode journalier (fichiers 00:00:00 de pm2) - "
              "repli automatique par instance si besoin.")
    else:
        print("  Mode plage precise (heures personnalisees).")

    # 4. Paire(s) explicitement demandee(s) en argument ('all' par defaut :
    # equivalent de l'option "Toutes les paires" de gblogspm2_ihm.py, sans
    # question interactive).
    pairs_requested = None if args.pairs.strip().lower() == "all" else \
        {x.strip() for x in args.pairs.split(",") if x.strip()}

    # 5. Traitement par instance (deux passes, cf. docstring de parse_cycles
    # et collect_instance_cycles : identique a gblogspm2_ihm.py).
    run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_zip_path = os.path.join(script_dir, f"gunbot_logs_processed_{run_ts}.zip")
    written_filenames: list[str] = []

    with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED) as out_zf:
        for instance in instances:
            selected = select_files_by_bounds(groups[instance], start_dt, end_dt)
            print(f"\n  Instance {instance} : fichiers selectionnes d'apres les cycles "
                  f"reellement presents (archives + fichier courant).")

            if not selected:
                print(f"  Instance {instance} : aucun fichier dans/autour de la periode, ignoree.")
                continue

            print(f"\n  Traitement de l'instance {instance} "
                  f"({len(selected)} fichier(s) selectionne(s)) :")
            for ts, fpath in selected:
                print(f"    - {os.path.basename(fpath)}")

            source_filepaths = [f for _, f in selected]

            # Passe 1 : metadonnees seules (sans corps), toutes paires
            # confondues - determine les paires presentes et les stats
            # d'anomalies de l'instance, sans jamais garder de texte de
            # cycle en memoire.
            meta_cycles, stats = collect_instance_cycles(source_filepaths, keep_body=False)
            print(f"    {len(meta_cycles)} cycle(s) detecte(s) "
                  f"({stats['tag_mode']} en mode balise, {stats['legacy_mode']} en mode herite).")
            if any(stats[k] for k in (
                "content_pair_mismatch", "pending_meta_overwritten",
                "orphan_end", "unclosed_begin",
            )):
                print(f"    ! Anomalies : {stats['content_pair_mismatch']} desaccord(s) contenu/cycle sur la paire, "
                      f"{stats['pending_meta_overwritten']} tableau(x) perdu(s) sans rattachement, "
                      f"{stats['orphan_end']} END orphelin(s), "
                      f"{stats['unclosed_begin']} BEGIN jamais referme(s) (rejetes).")

            if not meta_cycles:
                print("    X Aucun cycle trouve pour cette instance, ignoree.")
                continue

            # 5bis. Selection de paire(s) : intersection entre les paires
            # detectees et celles demandees en argument (toutes par
            # defaut). Pas de question interactive possible ici (cron) :
            # une paire explicitement demandee mais absente est simplement
            # ignoree pour cette instance (peut etre presente sur une
            # autre instance).
            pair_counts = Counter(c["pair"] for c in meta_cycles)
            if len(pair_counts) > 1:
                print(f"    {len(pair_counts)} paire(s) distincte(s) detectee(s) : "
                      f"{', '.join(f'{p} ({n})' for p, n in sorted(pair_counts.items()))}")
            if pairs_requested is None:
                selected_pairs = set(pair_counts.keys())
            else:
                selected_pairs = set(pair_counts.keys()) & pairs_requested
                if not selected_pairs:
                    print(f"    X Aucune des paires demandees (--pairs) presente pour cette instance, ignoree.")
                    del meta_cycles
                    continue
            del meta_cycles

            # pair_suffix n'est ajoute au nom de fichier que si plusieurs
            # paires sont effectivement conservees pour cette instance
            # (comportement inchange par rapport a gblogspm2_ihm.py).
            pairs_to_process = sorted(selected_pairs)
            add_pair_suffix = len(pairs_to_process) > 1

            for pair in pairs_to_process:
                # Passe 2 (par paire retenue) : reparse les memes fichiers,
                # filtree sur cette seule paire (pair_filter) - seul son
                # corps est construit/garde en memoire, ecrit dans
                # l'archive puis libere avant de passer a la paire
                # suivante.
                group_cycles, _pair_stats = collect_instance_cycles(
                    source_filepaths, pair_filter={pair}
                )
                if not group_cycles:
                    continue
                group_cycles.sort(key=lambda c: c["timestamp"])

                pair_suffix = pair if add_pair_suffix else None

                if filter_mode:
                    cycles_to_render = filter_cycles_by_candle(group_cycles, tf_minutes)
                    label = pair_suffix or instance
                    print(f"    [{label}] {len(cycles_to_render)} cycle(s) conserve(s) "
                          f"apres filtrage (TF {tf_minutes} min).")
                else:
                    cycles_to_render = group_cycles

                output_filename = build_output_filename(instance, group_cycles, pair_suffix)
                period_start = group_cycles[0]["timestamp"]
                period_end = group_cycles[-1]["timestamp"]
                stats_header = build_stats_header(
                    instance, pair_suffix, period_start, period_end, stats, len(group_cycles)
                )
                content = format_output(cycles_to_render, tf_minutes, stats_header=stats_header)
                out_zf.writestr(output_filename, content)
                written_filenames.append(output_filename)
                del content

                stats_json_filename = output_filename[:-len(".txt")] + ".stats.json"
                stats_json_content = build_stats_json(
                    instance, pair_suffix, period_start, period_end, stats, len(group_cycles)
                )
                out_zf.writestr(stats_json_filename, stats_json_content)
                written_filenames.append(stats_json_filename)

                del group_cycles, cycles_to_render

    if not written_filenames:
        os.remove(output_zip_path)
        print("\nX Aucune instance n'a pu etre traitee.")
        sys.exit(1)

    print(f"\n  OK Archive de sortie creee : {os.path.basename(output_zip_path)}")
    for filename in written_filenames:
        print(f"    - {filename}")


if __name__ == "__main__":
    main()
