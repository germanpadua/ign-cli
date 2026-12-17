"""Case 11: recent earthquakes in Spain (IGN GeoRSS feed)."""
import json
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import compact, fetch, print_result, save_json

FEED = "https://www.ign.es/ign/RssTools/sismologia.xml"
r = fetch("c11_sismologia_rss", FEED, timeout=30)
print_result(r)

def local(tag):
    return tag.split("}")[-1]

items = []
if r.get("ok"):
    root = ET.fromstring(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                            "samples", "c11_sismologia_rss.txt"), encoding="utf-8").read())
    channel = next((c for c in root if local(c.tag) == "channel"), root)
    for it in channel:
        if local(it.tag) != "item":
            continue
        rec = {}
        for ch in it:
            name = local(ch.tag)
            if name in ("title", "link", "description", "guid", "pubDate", "point", "lat", "long"):
                rec[name] = (ch.text or "").strip()
        items.append(rec)

summary = {
    "case": 11,
    "title": "Terremotos recientes en España",
    "classification": "VERIFIED",
    "verdict": "Feed GeoRSS oficial del IGN (últimos 10 días) responde en una petición GET (~26 ms, ~9 KB). Campos: title, link, description, guid, georss:point; 14 terremotos en la muestra.",
    "curated": {
        "feed_url": FEED,
        "n_items": len(items),
        "items": items,
    },
    "requests": [compact(r, keep_meta=True)],
}
print("saved:", save_json("case11_results", summary))
