"""Is it time to update? Prints go=yes or go=no for the workflow. Yes if someone started it by hand, any page is 5.5 hours old, or a page is from an earlier day in Idaho."""
import datetime as dt, json, pathlib, sys
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).parent

def due(now, built):
    z = ZoneInfo("America/Boise")
    return not built or now - min(built) >= dt.timedelta(hours=5.5) or min(built).astimezone(z).date() < now.astimezone(z).date()

def built(path):
    """When a page was last built. A page that's missing or unreadable counts as very old, so it gets made."""
    try: return dt.datetime.fromisoformat(json.JSONDecoder().raw_decode(path.read_text().split("const D=", 1)[1])[0]["built"])
    except (OSError, IndexError, KeyError, ValueError): return dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)

if __name__ == "__main__":
    b = [built(ROOT / ("index.html" if i == 0 else h["slug"] + ".html")) for i, h in enumerate(json.loads((ROOT / "hills.json").read_text()))]
    print("go=" + ("yes" if sys.argv[1:] != ["schedule"] or due(dt.datetime.now(dt.timezone.utc), b) else "no"))
