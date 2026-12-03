"""Second worker for the random-pick placebo: runs seeds 19 down to 10, skipping seeds already saved."""
from pathlib import Path
from cc_engine import Cfg, Data, run
R = Path(__file__).resolve().parent.parent / "results"
data = Data()
for k in range(19, 9, -1):
    f = R / f"bt_placebo_{k:02d}_equity.csv"
    if f.exists():
        continue
    eq, calls, closed = run(Cfg(random_pick=True, seed=k), data)
    eq.to_csv(f)
    print("done seed", k, flush=True)
