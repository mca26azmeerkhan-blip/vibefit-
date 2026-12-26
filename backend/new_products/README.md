# Current product collection

This collection is separate from the legacy 2011–2016 catalogue. Put source
images in this folder and copy `products.template.csv` to `products.csv`.

Each row needs a real image, product name, exact existing product type, colour,
usage, verified INR price, product-page URL, store name, at least one style tag,
and the date the product details were checked (`YYYY-MM-DD`). Separate style
tags with semicolons, for example `genz;streetwear;oversized`. Optional pattern,
fit, season, and formality fields may be added when known.

Only add product images you are allowed to use. The importer does not crawl
retailer websites and does not invent prices, product links, or image metadata.

From `backend/`, run `python add_products.py`. The importer validates every row,
uses the existing trained MobileNetV3 model to generate a real 128-D embedding
for each image, appends previously unseen store links, saves a versioned aligned
snapshot, and atomically publishes it for the recommendation engine. Existing
legacy catalogue files are not changed. Repeated imports skip links already in
the current collection. `python add_products.py --replace` makes the current
collection contain only rows in `products.csv`; earlier snapshots remain as backups.

The web and Flutter recommendation flows use the current collection only. Until
the first non-empty snapshot is imported, recommendations report that the
current collection is missing instead of showing legacy products.

The importer does not train a new compatibility model. It uses the existing
image encoder for new product images and the engine's occasion, colour, style-tag,
budget, and compatibility ranking rules. Style-fit scores are ranking scores,
not calibrated probabilities that a person will like the outfit.
