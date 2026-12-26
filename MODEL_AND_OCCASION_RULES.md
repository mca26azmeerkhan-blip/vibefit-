# VibeFit prompt, model, and occasion rules

This guide describes the code and notebook that are in this workspace. It separates trained model behavior from rules written directly in the application. That distinction matters: a venue or outfit rule listed below was not automatically learned by the model unless the training section says so.

## 1. What happens to a request

Example prompt:

> I want a relaxed beach-day outfit with shorts, sandals, and sun accessories, under ₹4,000

The live app processes it in this order:

1. The NLP bundle predicts an occasion, style vibe, and gender from the text. The app's Men/Women toggle overrides the gender prediction.
2. Small keyword parsers extract a venue, formality target, requested color, and budget. Venue and explicit rules can override the NLP occasion prediction.
3. The catalogue is filtered by requested gender plus Unisex, venue rules, product type, usage, and budget. Known children’s items are removed.
4. A rule-based ranker prefers suitable types, colors, seasons, and patterns. The compatibility MLP compares candidate pieces. Venue-specific style bonuses and constraints then adjust the ranking.
5. Three boards are built within the total budget. Standard boards have up to four products. Beach boards can have five: top, shorts, footwear, cap, sunglasses.
6. Swaps keep every non-selected item locked. The API takes an exact product ID so the cap and sunglasses can be swapped independently even though both have the `accessory` slot.

The natural-language parser is a small TF-IDF plus Logistic Regression bundle, not a general-purpose chat model. The app does not send the prompt to an LLM.

Clear style words such as `streetwear`, `Y2K`, `oversized`, `Gen Z`, `old money`, and `minimalist` can override the broad model style label. An explicit streetwear brief also narrows candidate article types toward graphic tees or shirts, jeans or relaxed bottoms, sneakers, and a small set of useful accessories. Product-title cues are weak evidence only; the catalogue has no reliable fit or fabric labels and cannot promise current trend accuracy.

## 2. How the three models were trained

Training code is in [VibeFit_Colab_Train_All_Models.ipynb](VibeFit_Colab_Train_All_Models.ipynb). The exported weights and catalogue are under `backend/vibefit_bundle/`.

### Model 1 — prompt intent

- The notebook creates **4,200 synthetic prompts** from templates. They are generated examples, not a log of real users.
- Seven occasion labels are used: `casual`, `date_night`, `ethnic`, `formal`, `party`, `smart_casual`, and `sports`.
- Prompt pieces are randomly combined from occasion phrases, style words, colors, optional gender phrases, optional venue phrases, optional budget phrases, and a prefix such as “recommend outfit for”.
- Three independent Logistic Regression classifiers predict occasion, style, and gender. Text features are TF-IDF word unigrams and bigrams, capped at 6,000 features.
- The synthetic set is split 80/20, stratified by occasion. Because train and test prompts come from the same template generator, these metrics measure recognition of that generated vocabulary. They do not establish accuracy on every way a person might phrase a request.
- The trained occasion model has no separate `beach`, `office`, or `wedding_hall` class. Venue recognition and dress-code overrides are application rules in `backend/engine.py`.

Occasion phrase families in the notebook include:

| Label | Template examples |
| --- | --- |
| Casual | college, campus, hangout, coffee, mall shopping, everyday wear, movie night, weekend, travel, airport |
| Date night | date night, dinner date, romantic/candlelight dinner, anniversary, fine dining, hotel dinner, rooftop date |
| Ethnic | wedding, Diwali, festive, sangeet, mehndi, puja, family function, Eid, reception, shaadi |
| Formal | office, interview, corporate meeting, presentation, workwear, conference, client meeting, internship |
| Party | clubbing, birthday/house/cocktail party, night out, rooftop party, New Year, farewell, prom |
| Smart casual | smart casual, brunch, cafe date, semi-formal, hotel lunch, family dinner, gallery, dinner with friends |
| Sports | gym, workout, fitness, running/jogging, activewear, cardio, badminton |

### Model 2 — product image classifier and visual embeddings

- Source images and metadata come from Kaggle’s `paramaggarwal/fashion-product-images-small` dataset, originally sourced from Myntra.
- The notebook maps catalogue product types into outfit slots, cleans color/usage labels, infers some pattern and formality tags from product names, and keeps records with local images.
- It samples at most 180 rows per gender × slot × usage group. The checked bundle contains 5,813 catalogue rows.
- A pretrained MobileNetV3-Small is fine-tuned for five epochs. Input images are resized to 160 × 160 for training; training applies horizontal flips and mild color/contrast changes.
- Three heads predict slot, usage, and gender. A 128-dimensional normalized visual embedding is also exported for each catalogue item.
- The 15% validation split is random and stratified by slot. The labels largely come from catalogue metadata and notebook rules, so the reported scores measure prediction of those labels rather than a human stylist's judgment.
- The 360 × 480 JPEGs served in the app are real catalogue display assets, not high-resolution photos. They are not the 160 × 160 training inputs. Replacing them with licensed larger originals may improve display quality but does not retrain this model; super-resolution can invent garment details.

### Model 3 — pair compatibility and FITB swaps

- The notebook creates 12,000 positive and 12,000 negative item pairs using a hand-written heuristic. It does not get outfit preferences from users or professional stylists.
- Pair features include visual-embedding cosine similarity, HSV color harmony, formality difference, usage agreement, neutral-color flags, busy-pattern clash, season agreement, a sports/formal clash flag, and one-hot slot-pair indicators.
- The Compatibility MLP has two hidden layers (96 and 48 units) and is trained with binary cross-entropy for 12 epochs. FITB checks choose one heuristic-positive option against three heuristic-negative options.
- The 80/20 pair split is random. Products can appear in many generated pairs, so related pairs can exist in both splits. The reported accuracy, F1, ROC-AUC, and FITB result measure imitation of the pair-generation heuristic; they are not proof of real-world outfit acceptance.
- The live backend softens the model logits and adds explicit stylist rules. The displayed style-fit score combines pair compatibility with a small style-to-product-type/title prior. It is a ranking score, not a calibrated probability of satisfaction.
- Beach boards have two accessory items. Because the trained Compatibility MLP has no `accessory/accessory` slot-pair one-hot category, `score_pair_batch()` explicitly bypasses the out-of-distribution MLP logit for `accessory + accessory` pairs and scores them with calibrated color harmony, visual embedding similarity, season compatibility, and a duplicate-articleType penalty.

### Catalogue facts that affect recommendations

- Platform labels are assigned deterministically across Myntra, Flipkart, and Amazon in the notebook. Prices are estimated from slot/usage ranges with a stable item-ID seed. They are **not verified current product listings or live prices**.
- Buy links are platform search links or generated Myntra paths. The app does not scrape live stock, size availability, or current price.
- Product type, gender, usage, season, and color labels can be noisy. The live engine already filters known children’s names, beanies on beach looks, denim or long-pants items mislabeled as beach shorts, and selected obvious gender/type mismatches.
- The checked catalogue's product years range from 2009 to 2018 and are concentrated in 2011–2012. It is a historical training sample, not a current Gen Z product feed. A narrow hygiene rule removes the Unisex `Tantra Printed T-shirts` family because a checked image is a cartoon tee and the cleaned title lost its kids label; adult Tantra men's and women's items remain eligible.

## 3. Occasion and venue rules currently used

Formality is a 1–5 target. A venue profile, when present, supplies its own allowed usage set and candidate exclusions. Profiles keep their hard exclusions even when the filtered catalogue is small; the recommendation layer can relax usage tags, but it does not add back a forbidden venue item. Venues without a dedicated profile use the generic occasion rules. The generic rules have their own small-pool fallbacks, described below.

### Venue keyword mapping

`VENUE_HINTS` is checked in the order defined in `engine.py`; the first matching phrase wins.

| Prompt words | Venue | Default occasion | Formality |
| --- | --- | --- | ---: |
| five star, Taj, fine dining, hotel | hotel | date night | 5 for five star/Taj/fine dining; otherwise 4 |
| rooftop | rooftop | date night | 4 |
| restaurant | restaurant | smart casual | 4 |
| dinner | restaurant | date night | 4 |
| brunch | cafe | smart casual | 3 |
| cafe, coffee | cafe | casual | 2 |
| club, lounge, bar | club | party | 4 |
| office, interview, corporate, meeting | office | formal | 5 |
| gym, workout, running, yoga, badminton | gym | sports | 1 |
| campus, college | campus | casual | 2 |
| temple, puja, pooja | temple | ethnic | 4 |
| mandap, banquet, wedding, shaadi, sangeet | wedding hall | ethnic | 4 |
| beach, Goa, resort, pool, vacation | beach | casual | 2 |
| airport, flight, travel, road trip | travel | casual | 2 |

Aliases are keyword rules, not learned venue classes. The specific `fine dining` phrase is checked before generic `hotel`. If a prompt contains multiple venue keywords, the first matching entry in `VENUE_HINTS` decides the venue.

### Dedicated venue profiles

| Venue | Allowed catalogue usages | Current preferences and exclusions |
| --- | --- | --- |
| Beach | casual, smart casual, sports | Light/coastal colors; light tops and shorts; sandals/flip-flops/flats; caps and sunglasses. Excludes jeans, belts, wallets, gym footwear, beanies, children’s items, denim/long-pants mislabeled as shorts. Two accessories are kept distinct. Generic women’s beach prompts use separates; an explicit dress/one-piece request can use a one-piece. |
| Hotel | party, smart casual, formal | Dark jewel tones and neutrals; solid/textured patterns; heels/formal shoes/flats. Excludes T-shirts, sweatshirts, shorts, leggings, trackwear, flip-flops, sports shoes/sandals, backpacks, caps, jeans, sandals. Printed/checked tops are removed when enough alternatives exist. |
| Rooftop | party, smart casual, formal | Evening neutrals/jewel tones; solid/textured patterns; heels/formal shoes/flats. Excludes T-shirts, sweatshirts, shorts, leggings, trackwear, flip-flops, sports footwear, backpacks, caps, jeans. |
| Office | formal, smart casual | White/navy/black/gray/beige/brown/cream; solid/striped; formal shoes/flats/heels. Excludes T-shirts, sweatshirts, shorts, leggings, flip-flops, sports shoes/sandals, caps, jeans, skirts, clutches, dresses, jumpsuits. Printed/checked tops are removed when enough alternatives exist. |
| Temple | ethnic | Warm festive colors and solid/textured/floral patterns; flats/sandals/formal shoes/heels. Excludes shorts, trackwear, sports shoes, flip-flops, caps, backpacks, western dresses/jumpsuits/jeans/skirts/leggings, T-shirts, tops, shirts, tunics, sweaters, sweatshirts, and blazers. |
| Gym | sports | Sports usage, summer/spring/all-season preference, sports shoes or sports sandals. Excludes formal/everyday garments and accessories such as shirts, blazers, jeans, trousers, skirts, dresses, ethnic wear, handbags, clutches, jewelry, belts, ties, and wallets. |
| Club | party, smart casual | Black/red/jewel tones; solid/textured; heels/formal/casual shoes. Excludes trackwear, flip-flops, sports footwear, backpacks, caps, ethnic outfits, and T-shirts. |
| Travel | casual, sports, smart casual | Neutral/blue/olive palette; solid/striped; sports shoes/casual shoes/flats. Excludes heels, formal shoes, sarees, lehenga, clutches, suits, and blazers. |
| Restaurant | smart casual, party, formal | Refined dark neutrals & jewel tones; solid/textured/striped; heels/formal shoes/flats/casual shoes. Excludes T-shirts, sweatshirts, trackwear, shorts, leggings, flip-flops, sports footwear, backpacks, caps, and ethnic wear; removes printed/checked tops when enough alternatives exist. |
| Cafe | casual, smart casual | Soft daytime tones (beige, white, cream, olive, blue, pink, peach); solid/striped/floral/checked; casual shoes/flats/sandals. Excludes trackwear, flip-flops, sports footwear, suits, blazers, sarees, lehenga, formal shoes, and ties. |
| Campus | casual, smart casual | Everyday student palette; casual shoes/sports shoes/flats/sandals; backpacks & watches welcome. Excludes suits, blazers, sarees, lehenga, heels, formal shoes, clutches, ties, Nehru jackets, and tracksuits. |
| Wedding hall | ethnic, party | Festive celebratory palette (maroon, red, gold, cream, pink, mustard, green, teal, navy); solid/textured/floral; heels/flats/formal shoes/sandals. Excludes trackwear, shorts, T-shirts, sweatshirts, jeans, sports footwear, flip-flops, backpacks, caps, and leggings. |
| Holi | casual | Bright or light-color tops with comfortable casual bottoms; sandals or flip-flops. Outfits stay within the stated budget. |

### Occasion matrix: current filters and the next styling layer

The occasion label is one part of a look. It should set the broad styling direction; venue, activity, user requests, weather, and dress code then refine it. The outfit recipe below is a design target for a future rule layer, not a claim that today’s engine enforces every detail.

| Occasion | Enforced today | Recommended outfit rule to add |
| --- | --- | --- |
| Casual | Excludes ethnic types. Uses casual/smart-casual catalogue tags when there are enough candidates. | Choose relaxed separates, then footwear for the activity; shorts only when requested or the setting/weather supports them. Keep accessories optional and useful. |
| Date night | Tries to exclude sportswear, T-shirts, sweatshirts, backpacks, and caps; the generic filter relaxes if fewer than 12 alternatives remain. | Use one polished focal piece, coordinated separates or a dress, dress-appropriate footwear, and at most one or two deliberate accessories. Let the stated venue decide how formal it gets. |
| Ethnic | Tries to select ethnic garments and occasion-appropriate footwear/accessories; the generic filter relaxes below 8 candidates. | First honor the named event or garment preference. Match footwear and accessory formality to the event; never infer religious or modesty preferences from gender. |
| Formal | Shares the generic dressy filter with date night/party. Office has a stronger dedicated profile. | Prefer tailored pieces, restrained color/pattern, and formal footwear; enforce required dress code and explicit user constraints. |
| Party | Shares the generic dressy filter with date night/formal. Club and rooftop have dedicated profiles. | Allow one statement color, pattern, or texture; keep the remaining pieces coordinated and footwear practical for the venue. |
| Smart casual | Excludes ethnic types and uses smart-casual/formal/casual catalogue tags when available. | Pair one structured piece with relaxed pieces. Avoid defaulting to gymwear; only offer shorts when the prompt, climate, and venue support them. |
| Sports | Tries to select athletic types and falls back to a broader pool below 8 candidates. Gym has a dedicated profile. | Parse the activity first, then choose matching top, bottom, and sport-specific footwear. Accessories should help the activity; do not treat every sport as the same kit. |

These recommendations reflect common dress-code guidance, while leaving room for personal preference. A wedding invitation’s stated dress code should lead the recommendation; venue and weather refine it ([The Knot’s wedding guest guide](https://www.theknot.com/content/what-to-wear-to-a-wedding)). Beach days and beach-formal events need different levels of polish, and shoe choice should account for sand or other surfaces ([Reiss dress-code guide](https://www.reiss.com/lu/en/the-guide/dress-code-guide), [Glamour beach-wedding guide](https://www.glamour.com/story/what-to-wear-to-a-beach-wedding-as-a-guest)).

### Generic occasion rules

These apply when a venue has no dedicated profile (for example restaurant, cafe, campus, or wedding hall). A dedicated profile is not discarded just because its pool is small.

- **Casual and smart casual:** remove ethnic product types. Usage tags then select from the matching casual/smart-casual group when enough candidates exist.
- **Date night, formal, and party:** try removing athletic types, T-shirts, sweatshirts, backpacks, and caps. Use that filtered pool when it contains at least 12 rows; otherwise keep the broader non-ethnic pool.
- **Sports:** try track pants, tracksuits, shorts, sports shoes/sandals, flip-flops, leggings, T-shirts, capris, watches, caps, and backpacks. If fewer than 8 rows match, the engine falls back to the broader adult gender/unisex catalogue.
- **Ethnic:** try ethnic clothing plus footwear/accessories such as flats, sandals, formal shoes, heels, clutches, handbags, jewelry, and watches. If fewer than 8 rows match, the engine falls back to the broader adult gender/unisex catalogue.
- For all occasions, usage tags are a soft filter when fewer than 18 candidates remain: the engine then uses the already occasion-filtered pool. Dedicated venue exclusions remain in effect.
- Candidate rank considers explicit color, preferred venue colors, patterns, season, usage, and formality. The MLP and color/slot-specific rules rank compatible items. The price ceiling remains hard.

## 4. Rules worth adding across all occasions

Keep hard constraints separate from preferences. A hard rule should reject an unsuitable item; a preference should only move it down the list.

### Hard constraints to standardize

1. User-specified item requirements and exclusions (`shorts`, `no heels`, `long sleeves`, `no leather`) must be preserved for every board and swap.
2. Occasion × venue compatibility: formal vs casual vs sport vs ethnic, including exceptions such as a beach party or a wedding reception.
3. Slot completeness and valid combinations: top + bottom or one-piece, suitable footwear, and a venue-appropriate accessory count.
4. Budget, age-appropriate catalogue rows, valid gender/unisex categories, and product availability.
5. Weather/season and activity suitability, based on reliable product/material data instead of title guesses.
6. Cultural, religious, and modesty preferences only when users choose them; do not assume them from gender or venue.

### Soft styling rules to add and evaluate

1. **Color:** harmonies, value/contrast, repeat one anchor color, limit dominant color families, and treat a bright accent as optional. Respect an explicit user color first.
2. **Silhouette and proportion:** balance loose/structured, cropped/long, fitted/relaxed pieces where fit metadata exists.
3. **Fabric and climate:** linen/cotton/breathability for heat, layering for cold, water-friendly materials for pool/beach. Current catalogue material metadata is too limited to enforce this reliably.
4. **Pattern and texture:** avoid competing statement patterns; use texture where the occasion allows it.
5. **Footwear and accessories:** choose by activity and surface; support multiple accessories where useful; explain why each was selected.
6. **Look diversity:** generate genuinely distinct style directions while preserving the request, not just different colors or stores.
7. **Personalization:** retain the user's likes, dislikes, fit/size needs, preferred brands, and price ceiling when provided.

## 5. Gaps to address next

1. Expand real-world coverage for multi-item constraints (`no heels`, `long sleeves`, `no leather`) and weather/material metadata (linen/cotton/breathable fabrics).
2. Build a reviewed catalogue-quality layer for age, fabric, occasion, item type, and real product/store mapping. Current prices and store assignments are estimates.
3. Collect real feedback: per-item keep/remove, full-look rating, swap acceptance, and user reason. The app now offers an optional anonymous yes/no look vote. It stores occasion/style/color/budget, item IDs, and style fit; it does not store the raw prompt, name, or account ID. Feedback is not currently used to train a model. Train and calibrate a re-ranker after enough feedback is available, with held-out users/prompts.
4. Add a prompt regression matrix for every occasion × venue × gender × budget band. Check hard-rule violations, missing slots, duplicates, total price, color diversity, and accepted swaps.
5. Note: Dedicated venue profiles now cover all 12 venues (`beach`, `hotel`, `rooftop`, `office`, `temple`, `gym`, `club`, `travel`, `restaurant`, `cafe`, `campus`, `wedding_hall`), and `parse_intent()` uses multi-cue word-boundary matching to handle compound prompts such as `"beach wedding"`, `"party on a beach"`, `"brunch at a cafe"`, and `"fine-dining date at a hotel"`.

The core recommendation is to keep explicit venue/occasion guardrails for safety and completeness, while using the learned model to rank choices inside those constraints. Re-train the compatibility model only after collecting human pairwise preferences; the current compatibility training labels are the rules themselves.

## 6. Trending now feed

`backend/trends.json` is a small, manually curated list of style themes. Update `last_updated` whenever the list changes and set each card's `date_added` when it is introduced. Keep the report/source title and link with each entry. The backend validates the feed and creates retailer search URLs from `search_words`; it does not fetch store pages or store product prices, stock, or images. Web and Flutter filter cards by gender and show the feed's last-updated date. The trend references are editorial signals, not live store rankings.

For Gen Z styling, offer distinct opt-in aesthetics instead of treating a generation as one style. BCG reports that younger shoppers' discovery journeys are more product- and trend-led than brand-led. The BoF–McKinsey 2027 survey places price, durability, craftsmanship, trend, and fit among important fashion priorities ([BCG Future of Fashion](https://www.bcg.com/publications/2025/how-gen-z-gen-alpha-rewiring-fashion-industry), [State of Fashion 2027 consumer survey](https://www.mckinsey.com/~/media/mckinsey/industries/retail/our%20insights/state%20of%20fashion%202027/sof2027-pdf.pdf#page=52)). Practical app choices are streetwear/Y2K, clean/minimal, polished/preppy, sporty, bold/party, and ethnic. The current catalogue can support only a rough first pass; the strongest upgrade is a current, licensed feed with accurate product imagery, links, live prices, and size availability.
