"""Daily job for the public page: scan, then update the paper portfolios. Used by the GitHub workflow and locally.
    python site_job/run_daily.py
If the scan returns too little data, nothing is overwritten and the job exits with an error.
While the U.S. market is open the day's prices are not final, so the job changes nothing (pass --force to override)."""
import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))


def market_open_now() -> bool:
    now = dt.datetime.now(ZoneInfo("America/New_York"))
    return now.weekday() < 5 and dt.time(9, 30) <= now.time() < dt.time(16, 10)


if __name__ == "__main__":
    if market_open_now() and "--force" not in sys.argv:
        print("The U.S. market is open, so closing prices are not final. Nothing was changed. "
              "Run again after 4:10 pm New York time, or pass --force.")
        sys.exit(0)
    import daily_scan  # noqa: E402
    import paper_portfolio  # noqa: E402
    rc = daily_scan.main()
    if rc != 0:
        sys.exit(rc)
    sys.exit(paper_portfolio.main())
