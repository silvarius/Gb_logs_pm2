#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de gblogspm2_arg.py : rotation pm2 pendant le traitement et
entrelacement des paires.

Lancement : python3 -m unittest test_gblogspm2_arg
"""

import contextlib
import io
import os
import re
import tempfile
import unittest
import zipfile
from datetime import datetime
from unittest import mock

import gblogspm2_arg as gb

PAIRS = ("USDC-BTC", "USDC-SOL")
CURRENT = "gbp2-out.log"


def cycle(pair, ts):
    t_ms = int(datetime.strptime(ts, "%Y/%m/%d %H:%M:%S").timestamp() * 1000)
    return "\n".join([
        "┌──────┐",
        "│ │ Version │ Round │ Exchange │ Pair │ Strategy │ Timestamp │",
        "├──────┤",
        f"│ │ GB 31.6.4 │ 1 │ hyperliquid │ {pair} │ custom/custom │ {ts} │",
        "└──────┘",
        f"[GBLOG:BEGIN schema=1 pair={pair} t_ms={t_ms}]",
        f"corps {pair} {ts}",
        f"[GBLOG:END schema=1 pair={pair} status=ok t_ms={t_ms + 1}]",
    ]) + "\n"


def rotate(log_dir):
    """Rotation de pm2-logrotate : copie vers une archive, puis vidage du
    fichier courant sur place ; le bot continue ensuite d'y ecrire."""
    current = os.path.join(log_dir, CURRENT)
    with open(current, "rb") as f:
        content = f.read()
    with open(os.path.join(log_dir, "gbp2-out__2026-12-22_06-08-40.log"), "wb") as f:
        f.write(content)
    with open(current, "w", encoding="utf-8") as f:
        f.write("".join(cycle(p, "2026/12/22 06:08:41") for p in PAIRS))


class RotationPendantTraitement(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log_dir = tmp.name
        with open(os.path.join(self.log_dir, CURRENT), "w", encoding="utf-8") as f:
            f.write("".join(cycle(p, "2026/12/22 05:00:00") for p in PAIRS))

    def run_script(self):
        argv = ["gblogspm2_arg.py", "--dir", self.log_dir, "--mode", "precise",
                "--start", "2026-12-21 06:00:00", "--end", "2026-12-22 06:00:00"]
        with mock.patch("sys.argv", argv), contextlib.redirect_stdout(io.StringIO()):
            gb.main()
        [name] = [n for n in os.listdir(self.log_dir) if n.endswith(".zip")]
        with zipfile.ZipFile(os.path.join(self.log_dir, name)) as z:
            return "".join(z.read(n).decode("utf-8")
                           for n in z.namelist() if n.endswith(".txt"))

    def assert_cycles_presents(self, output):
        for pair in PAIRS:
            self.assertIn(f"corps {pair} 2026/12/22 05:00:00", output)

    def test_rotation_entre_deux_paires(self):
        original = gb.collect_instance_cycles
        rotated = []

        def collect(filepaths, *args, **kwargs):
            result = original(filepaths, *args, **kwargs)
            if kwargs.get("pair_filter") and not rotated:
                rotated.append(True)
                rotate(self.log_dir)
            return result

        with mock.patch.object(gb, "collect_instance_cycles", collect):
            output = self.run_script()
        self.assert_cycles_presents(output)

    def test_rotation_avant_la_liste_des_archives(self):
        original = gb.scan_out_files

        def scan(directory):
            rotate(self.log_dir)
            return original(directory)

        with mock.patch.object(gb, "scan_out_files", scan):
            output = self.run_script()
        self.assert_cycles_presents(output)
        for pair in PAIRS:
            self.assertEqual(output.count(f"corps {pair} 2026/12/22 05:00:00"), 1)


# Format d'en-tete attendu par le scan gunmaster (scan_sources.HEADER_RE).
HEADER_RE = re.compile(
    r"^GB_\S+ (?P<pair>\S+)@(?P<exchange>\S+) Round #(?P<round>\d+) "
    r"(?P<ts>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})"
)


def table(pair, round_, ts):
    return ["┌──────┐",
            "│ │ Version │ Round │ Exchange │ Pair │ Strategy │ Timestamp │",
            "├──────┤",
            f"│ │ GB 31.6.4 │ {round_} │ hyperliquid │ {pair} │ custom/custom │ {ts} │",
            "└──────┘"]


def tag(kind, pair, t_ms):
    return f"[GBLOG:{kind} schema=1 pair={pair} exchange=hyperliquid t_ms={t_ms}]"


def log(short, text):
    return f"[fvg v0-16-0 [{short}]] {text}"


T0 = 1797897600000  # 2026-12-22 00:00:00 UTC


class Entrelacement(unittest.TestCase):

    def parse(self, *files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        paths = []
        for i, lines in enumerate(files):
            paths.append(os.path.join(tmp.name, f"{i}.log"))
            with open(paths[-1], "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        cycles, _stats = gb.collect_instance_cycles(paths)
        for c in cycles:
            self.assertRegex(c["header"], HEADER_RE)
        return cycles

    def test_tableaux_groupes_et_blocs_qui_se_chevauchent(self):
        cycles = self.parse([
            *table("USDC-BTC", 7, "2026/12/22 00:00:00"),
            "[WS_DEBUG] avant le second tableau",
            *table("USDC-SOL", 8, "2026/12/22 00:00:01"),
            tag("BEGIN", "USDC-BTC", T0),
            log("BTC", "a"),
            tag("BEGIN", "USDC-SOL", T0 + 1000),
            log("SOL", "b"),
            log("BTC", "c"),
            "  Position: BTC",
            log("SOL", "d"),
            '[fvg] OrderManager DIAG (USDC-BTC) = {"pair":"USDC-BTC"}',
            tag("END", "USDC-SOL", T0 + 1001),
            tag("END", "USDC-BTC", T0 + 2),
            "reached end of user code",
        ])
        self.assertEqual([(c["pair"], c["round"]) for c in cycles],
                         [("USDC-BTC", "7"), ("USDC-SOL", "8")])
        btc, sol = (c["body"] for c in cycles)
        self.assertEqual(btc[:4], [log("BTC", "a"), log("BTC", "c"), "  Position: BTC",
                                   '[fvg] OrderManager DIAG (USDC-BTC) = {"pair":"USDC-BTC"}'])
        self.assertEqual(sol, [log("SOL", "b"), log("SOL", "d")])
        self.assertIn("reached end of user code", btc + sol)

    def test_balise_sans_tableau_datee_et_numerotee(self):
        cycles = self.parse([
            *table("USDC-BTC", 7, "2026/12/22 00:00:00"),
            tag("BEGIN", "USDC-BTC", T0),
            tag("END", "USDC-BTC", T0 + 1),
            tag("BEGIN", "USDC-BTC", T0 + 5000),
            tag("END", "USDC-BTC", T0 + 5001),
        ])
        self.assertEqual([HEADER_RE.match(c["header"])["ts"] for c in cycles],
                         ["2026/12/22 00:00:00", "2026/12/22 00:00:05"])
        self.assertEqual(cycles[1]["round"], "7")

    def test_tableau_et_balise_de_part_et_d_autre_d_une_rotation(self):
        first = [*table("USDC-BTC", 6, "2026/12/22 00:00:00"),
                 tag("BEGIN", "USDC-BTC", T0), tag("END", "USDC-BTC", T0 + 1),
                 *table("USDC-BTC", 7, "2026/12/22 00:00:05")]
        second = [tag("BEGIN", "USDC-BTC", T0 + 5000), tag("END", "USDC-BTC", T0 + 5001)]
        cycles = self.parse(first, second)
        self.assertEqual([c["round"] for c in cycles], ["6", "7"])

    def test_logs_sans_balises_inchanges(self):
        cycles = self.parse([
            *table("USDC-BTC", 1, "2026/12/22 00:00:00"), "un",
            *table("USDC-SOL", 2, "2026/12/22 00:00:01"), "deux",
        ])
        self.assertEqual([(c["pair"], c["body"]) for c in cycles],
                         [("USDC-BTC", ["un"]), ("USDC-SOL", ["deux"])])


class RetentionPendantTraitement(unittest.TestCase):
    """La retention de pm2-logrotate supprime la plus ancienne archive
    pendant le traitement."""

    ARCHIVE = "gbp2-out__2026-12-21_19-02-39.log"

    setUp = RotationPendantTraitement.setUp
    run_script = RotationPendantTraitement.run_script

    def add_archive(self):
        path = os.path.join(self.log_dir, self.ARCHIVE)
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(cycle(p, "2026/12/21 19:00:00") for p in PAIRS))
        return path

    def run_with_removal(self, name):
        """Supprime l'archive juste avant le premier appel de gb.<name>."""
        path = self.add_archive()
        original = getattr(gb, name)

        def removing(*args, **kwargs):
            if os.path.exists(path):
                os.remove(path)
            return original(*args, **kwargs)

        with mock.patch.object(gb, name, removing):
            return self.run_script()

    def assert_nothing_left(self):
        self.assertEqual(
            [n for n in os.listdir(self.log_dir)
             if os.path.isdir(os.path.join(self.log_dir, n))], [])

    def test_suppression_avant_lecture_des_bornes(self):
        output = self.run_with_removal("select_files_by_bounds")
        self.assertIn("corps USDC-SOL 2026/12/21 19:00:00", output)
        self.assert_nothing_left()

    def test_suppression_entre_deux_paires(self):
        output = self.run_with_removal("build_stats_header")
        self.assertIn("corps USDC-SOL 2026/12/21 19:00:00", output)

    def test_suppression_entre_liste_et_gel(self):
        path = self.add_archive()
        original = gb.scan_out_files

        def listing(directory):
            groups = original(directory)
            os.remove(path)
            return groups

        with mock.patch.object(gb, "scan_out_files", listing):
            output = self.run_script()
        self.assertIn("corps USDC-SOL 2026/12/22 05:00:00", output)
        self.assert_nothing_left()


if __name__ == "__main__":
    unittest.main()
