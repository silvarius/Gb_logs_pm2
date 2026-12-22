#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de gblogspm2_arg.py : rotation pm2 pendant le traitement.

Lancement : python3 -m unittest test_gblogspm2_arg
"""

import contextlib
import io
import os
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


if __name__ == "__main__":
    unittest.main()
