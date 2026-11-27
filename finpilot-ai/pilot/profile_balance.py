"""Profil (cProfile) du diagnostic de bilan sur un volume donné ; usage : python pilot/profile_balance.py 5000 24."""

import cProfile
import pstats
import sys

sys.path.insert(0, "pilot")
import perf  # noqa: E402

a, p = int(sys.argv[1]), int(sys.argv[2])
cProfile.run("perf.run_balance(a, p)", "/tmp/prof.out")
pstats.Stats("/tmp/prof.out").sort_stats("cumulative").print_stats(18)
