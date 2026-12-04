"""Local preview: the Open Seforim site and all readers (openseforim-site/tools/serve_all.py) plus this reader,
which is not yet in the site's WORKS. Nothing in the site repo changes.

  py -3.13 scripts/serve_preview.py [port]   -> http://localhost:8768/mishnat-eretz-yisrael/
"""
import functools
import http.server
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT.parent / "openseforim-site"
sys.path.insert(0, str(SITE / "tools"))
import serve_all  # noqa: E402

serve_all.MOUNTS["mishnat-eretz-yisrael"] = ROOT / "docs"

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8768
    h = functools.partial(serve_all.Handler, directory=str(SITE))
    http.server.ThreadingHTTPServer(("127.0.0.1", port), h).serve_forever()
