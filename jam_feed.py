"""JAM Pedals (Shopify) -> XML stock/price feed for Xtento Stock Import.

Usage:
  python jam_feed.py                      # fetch jampedals.com, write docs/jampedals.xml
  python jam_feed.py --from-file x.json   # convert a saved products.json (offline test)

One polite pass per run (one request per 250 products, pause between pages).
If the site answers with anything that isn't the expected JSON (e.g. a bot check page),
the script exits with an error and leaves the previous XML untouched.
"""
import argparse, json, os, sys, time, urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

BASE = "https://www.jampedals.com/products.json?limit=250&page={}"
UA = "zaxos-stock-sync/1.0 (daily stock check)"
QTY_IN_STOCK = 5          # same convention as other suppliers (in stock = 5)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "jampedals.xml")


def fetch_all():
    products = []
    for page in range(1, 11):
        req = urllib.request.Request(BASE.format(page), headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode("utf-8")
        data = json.loads(body)  # raises on a challenge/HTML page -> run fails, old XML kept
        batch = data.get("products")
        if batch is None:
            raise ValueError("unexpected JSON, no 'products' key")
        if not batch:
            break
        products += batch
        time.sleep(3)
    return products


def code(sku):
    return "JAM-" + "-".join(sku.split())


def to_xml(products):
    items, seen = [], set()
    for p in products:
        for v in p.get("variants", []):
            sku = (v.get("sku") or "").strip()
            if not sku:
                continue
            c = code(sku)
            if c in seen:
                continue
            seen.add(c)
            avail = bool(v.get("available"))
            price = v.get("price") or ""
            regular = v.get("compare_at_price") or price   # regular price even during a sale
            title = p.get("title", "") + ("" if v.get("title") == "Default Title" else " / " + v.get("title", ""))
            items.append(
                "  <item>\n"
                f"    <sku>{escape(c)}</sku>\n"
                f"    <supplier_sku>{escape(sku)}</supplier_sku>\n"
                f"    <title>{escape(title)}</title>\n"
                f"    <available>{1 if avail else 0}</available>\n"
                f"    <qty>{QTY_IN_STOCK if avail else 0}</qty>\n"
                f"    <regular_price>{escape(str(regular))}</regular_price>\n"
                f"    <current_price>{escape(str(price))}</current_price>\n"
                "  </item>")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<products source="jampedals.com" generated="{now}" count="{len(items)}">\n'
            + "\n".join(items) + "\n</products>\n"), len(items)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-file")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.from_file:
        with open(a.from_file, encoding="utf-8") as f:
            products = json.load(f)["products"]
    else:
        products = fetch_all()
    if not products:
        sys.exit("no products returned - keeping the previous XML")
    xml, n = to_xml(products)
    if n < 20 and not a.from_file:
        sys.exit(f"only {n} items - looks wrong, keeping the previous XML")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(xml)
    print(f"wrote {n} items to {a.out}")


if __name__ == "__main__":
    main()
