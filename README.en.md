<p align="center">
  <img src="docs/banner.svg" alt="Neva Beauty — beauty salon on Koh Samui" width="100%">
</p>

<p align="center">
  <a href="README.md">🇷🇺 Русский</a> · <b>🇬🇧 English</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Jinja2-templates-B41717?logo=jinja&logoColor=white" alt="Jinja2">
  <img src="https://img.shields.io/badge/SEO-JSON--LD%20/%20schema.org-FF9900" alt="JSON-LD">
  <img src="https://img.shields.io/badge/Tests-1134%20unit%20%2B%203%20end--to--end-0A9396" alt="1134 unit tests and 3 end-to-end checks">
  <img src="https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white" alt="GitHub Actions">
  <img src="https://img.shields.io/badge/Hosting-GitHub%20Pages-222?logo=github&logoColor=white" alt="GitHub Pages">
  <img src="https://img.shields.io/badge/Lighthouse-A11y%20100%20%C2%B7%20SEO%20100%20%C2%B7%20Perf%2093--99-0CCE6B?logo=lighthouse&logoColor=white" alt="Lighthouse: A11y 100, SEO 100, Performance 93-99">
</p>

<p align="center">
  🌐 <a href="https://th.neva.beauty"><b>th.neva.beauty</b></a> — live in production
</p>

---

## About

**Neva Beauty — Koh Samui** is the website of a beauty salon on Koh Samui, Thailand.
The site serves Russian and English; the English version (`/en/`) is built, checked as a draft
and goes live in a single launch commit. Services: facials and injections, device-based treatments,
hair removal, hair care and body contouring.

This is a **migration of a running business off the Tilda page builder onto a custom
static site generator** — the entire price list carried over intact, the copy rewritten
for search engines and AI assistants. Content lives in YAML/JSON, templates are Jinja2,
and the output is clean static HTML served for free from GitHub Pages on a custom
domain: no CMS, no database, no paid hosting, no builder subscription.

Everything a visitor sees is assembled from single sources of truth, and
**193 prices plus the quality of all 25 pages in each language are guarded by automated
checks inside the deploy pipeline** — a wrong price or a broken link physically cannot reach production.

<table>
  <tr>
    <td align="center" width="33%">
      <img src="th.neva.beauty/assets/img/cat-kosmetologiya-700.webp" width="100%"><br>
      <sub><b>Facials & Injections</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="th.neva.beauty/assets/img/cat-apparatnaya-kosmetologiya-700.webp" width="100%"><br>
      <sub><b>Device-Based Treatments</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="th.neva.beauty/assets/img/cat-epilyaciya-700.webp" width="100%"><br>
      <sub><b>Hair Removal</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="th.neva.beauty/assets/img/cat-volosy-700.webp" width="100%"><br>
      <sub><b>Hair</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="th.neva.beauty/assets/img/cat-korrekciya-figury-700.webp" width="100%"><br>
      <sub><b>Body Contouring</b></sub>
    </td>
  </tr>
</table>

---

## 🛠 Tech stack

| Area | Tools |
|---|---|
| **Language / build** | Python 3.12, custom generator `build.py` |
| **Templating** | Jinja2 (inheritance, macros, partials) |
| **Data** | YAML (`site.yml`, `content.yml`, `products.yml`) + JSON (`prices.json`) |
| **SEO / AI data** | JSON-LD (schema.org) `@graph`, `sitemap.xml`, `llms.txt`, `robots.txt` |
| **Styling** | Plain CSS, eleven cascade layers (a twelfth, `multilingual.css`, with two languages), minified into one bundle via `rcssmin` |
| **Fonts** | Self-hosted Cormorant + Manrope: instanced and subset from variable masters (`fontTools`); two files with Cyrillic and Latin — Cormorant 600 and one variable Manrope 400–700; with two languages the set gains the “·” sign |
| **Languages** | Russian is the main language; English lives at `/en/` after launch and is built as a draft until then: language files and translation overlays in `generator/data/locales/`, a translation lock, a language switcher |
| **Graphics** | Inline SVG icons, responsive `WebP` (`Pillow`), decorative CSS backdrop with pointer parallax |
| **Testing** | 1134 unit tests (`pytest`) + `check_prices.py`, `check_content.py` and `check_i18n.py` over the built site (BeautifulSoup4) |
| **Analytics** | Yandex.Metrica: clicks on contact links are sent as the `contact` goal (channel, page, button place; `contacts by page` branch), exits to other sites as visit params `exits by page` |
| **CI/CD** | GitHub Actions → GitHub Pages, custom domain via `CNAME` |

---

## 🏗 Architecture

A single generator pass turns data into a finished site. Data, markup and prices are
separated and each has a single source of truth; the build is deterministic and
reproducible in CI.

```mermaid
flowchart LR
    subgraph SRC["Sources of truth"]
        A["site.yml<br/>business · contacts"]
        B["content.yml<br/>copy · FAQ · taxonomy"]
        C["prices.json<br/>service price reference"]
        P["products.yml<br/>product shelf reference"]
        L["locales/<br/>languages · translation overlays"]
    end
    subgraph GEN["generator/"]
        D["build.py<br/>orchestrator"]
        E["schema.py<br/>JSON-LD graph"]
        F["Jinja2 templates"]
    end
    A --> D
    B --> D
    C --> D
    P --> D
    L --> D
    D --> E
    D --> F
    E --> G["Static HTML<br/>th.neva.beauty/"]
    F --> G
    G --> H{{"check_prices.py · check_content.py · check_i18n.py · pytest<br/>deploy gates"}}
    H -->|OK| I["GitHub Actions"]
    I --> J["🌐 GitHub Pages<br/>th.neva.beauty"]
```

---

## ✨ Engineering highlights

- **🎯 Single source of truth for content.** The service taxonomy is declared once in
  `content.yml`; from it the generator derives navigation, breadcrumbs, category hub
  pages and “See also” cross-linking — sections can’t drift out of sync by design.
  A category holding a single service gets no page of its own and links straight to that
  service: the site has no empty wrapper pages.

- **💰 Price-accuracy guarantee.** `prices.json` is the only source of prices — 193 items.
  After the build, `check_prices.py` parses the generated HTML and compares against the
  reference not just the number, but the price-list section, the item caption and the
  promo label, failing on any mismatch. Prices are never duplicated in the copy either:
  `content.yml` carries a `{price:service:item}` placeholder that the build replaces with
  the figure from the price list — a service description and its FAQ cannot drift away
  from the table, even if someone forgets about them while editing.

- **🛡 Page quality under end-to-end checks.** `check_content.py` walks all 25 built pages of each
  language and fails the build on a trace of the old brand, a broken internal link, a missing
  image, duplicate meta tags, a wrong OG image size, invalid JSON-LD, a skipped heading
  level — and even on a glyph missing from the subset fonts. That last one is the price
  of self-hosting: a single Latin letter in a device name would silently fall back to a
  system font, and only a human eye would catch it.

- **🔎 Connected structured-data graph.** `schema.py` assembles one valid JSON-LD
  `@graph` (`Organization` + `BeautySalon` + `WebSite`), and pages append their own nodes:
  `Service`, `FAQPage`, `BreadcrumbList`, `ItemList` and `OfferCatalog`, where **every
  price-list item is its own `Offer` with a numeric price**. The `AggregateOffer` range is
  derived from that same catalog and cannot contradict it. Items that aren't sold
  separately (a thickness surcharge, a per-unit price for injectables) are flagged in the
  price list and stay out of the markup — otherwise the site would advertise a price you
  can't actually buy at.

- **🖼 Custom image pipeline.** The width ladder and `sizes` for every layout slot are
  declared once in `images.py`: the same table drives both the `WebP` derivative slicing
  and the `srcset` in the markup, so the browser can never request a file that doesn't
  exist. Master shots and the slicing rules live outside the published folder — only
  pixels somebody will actually download get deployed.

- **⚡ Performance.** Eleven CSS layers are concatenated into one minified `bundle.min.css`
  (one render-blocking request instead of eleven), the LCP image is preloaded, and fonts are
  instanced from variable masters: ten files and 220 KB became two files and ~41 KB (Cormorant 600, variable Manrope 400–700). Page weight
  dropped 51–60% across own files — home 512 → 306 KB, service page 362 → 215 KB. Measured
  on the live domain (Lighthouse 13, mobile profile, median of three runs): Accessibility
  100, SEO 100, Performance 93–99, CLS 0. Best Practices sits at 77 — third-party cookies
  from Yandex.Metrica, the deliberate price of having analytics. Two "obvious"
  optimizations were A/B tested and rejected on measurement: inlining CSS into `<head>`
  made LCP worse, and deferring Metrica changed nothing.
  Clicks on contact links (WhatsApp, Telegram, Instagram) are counted by one handler in
  `partials/metrika.html.j2`: `generator/contacts.py` puts `data-contact` and `data-place` marks on
  the links, and the `contact` goal carries channel, page and button place, with a
  `contacts by page` branch for page-to-messenger pairs. Exits to other sites, `mailto:` and `tel:`
  go out as visit params `exits by page`. `check_content.py` fails on a contact link without marks.

- **📅 Honest `lastmod` in the sitemap.** A page's date changes only when its content
  changed: the build compares a digest of the HTML against a journal, with asset
  fingerprints excluded from it. Search engines don't get 25 "updated" pages after one
  comma is fixed in the stylesheet.

- **🌐 Two languages from the same sources.** Russian is the main language: prices, structure
  and the set of pages come from it, while English is a translation overlay in
  `generator/data/locales/en/` (copy, price list, shelf, glossary, privacy policy). After launch, English pages live under
  `/en/`, each indexable pair of pages carries reciprocal `hreflang` (the privacy policy and the 404 page have none), and `x-default` is the English
  version. After launch the language is switched with an EN/RU pill in the header and a “Русский · English”
  line in the footer; there is no redirect by browser language — the visitor chooses. The
  `multilingual.css` layer goes last in the bundle and only with two languages.
  `check_i18n.py` checks page pairs, `hreflang`, links and the alphabet of each language, and
  the translation lock keeps a Russian edit from shipping without its English counterpart.

- **🌿 Preview and production from one build.** A `base_path` parameter prefixes asset
  links for a GitHub Pages sub-path preview and stays empty on the production domain —
  while SEO URLs are always absolute. `CNAME` is emitted into the artifact so the deploy
  never resets the custom domain.

- **🤖 `llms.txt` for AI assistants.** The generator publishes a machine-readable site map
  per the [llmstxt.org](https://llmstxt.org) standard — categories, services, products, prices and contacts.
- **🛍 A shelf without a cart.** `/kosmetika/` lists the products the salon sells as cards
  with `Product` + `Offer` markup; the sale happens in a messenger, and every price is
  checked against `products.yml` by the same parity test that guards service prices.

---

## 📁 Project structure

```
.
├─ generator/                 # Static site generator (Python)
│  ├─ build.py                #   build orchestrator
│  ├─ schema.py               #   JSON-LD (schema.org) assembly
│  ├─ images.py               #   width ladder and sizes for responsive images
│  ├─ typography.py           #   non-breaking spaces: prepositions, dashes, numbers
│  ├─ typography_rules.py     #   per-language prepositions and particles
│  ├─ indexnow.py             #   changed pages for Bing and Yandex after deploy
│  ├─ check_prices.py         #   price-parity test
│  ├─ check_content.py        #   end-to-end page quality checks
│  ├─ check_i18n.py           #   language checks: page pairs, hreflang, links, alphabet
│  ├─ language_switch.py      #   language switcher links
│  ├─ translation_status.py   #   what is still untranslated: `translation_status.py en`
│  ├─ lock_translation.py     #   translation lock: `lock_translation.py en`
│  ├─ make_images.py          #   WebP derivative slicing (run manually)
│  ├─ make_product_images.py  #   product master frames from brand renders (manual)
│  ├─ make_fonts.py           #   font instancing and subsetting (run manually)
│  ├─ data/
│  │  ├─ site.yml             #   business, contacts, config
│  │  ├─ content.yml          #   copy, FAQ, taxonomy
│  │  ├─ prices.json          #   service price reference (source of truth)
│  │  ├─ products.yml         #   product shelf reference (source of truth)
│  │  ├─ locales/             #   languages: <code>.yml, <code>/ folder — overlays, glossary, policy, lock
│  │  └─ lastmod.json         #   page digest journal for the sitemap
│  ├─ sources/                #   build inputs: css · icons · img · fonts (fonts/multilingual — fonts with the “·” sign)
│  ├─ templates/              #   Jinja2 templates and partials
│  └─ tests/                  #   1134 unit tests (pytest)
│
├─ th.neva.beauty/            # Generated site (served by GitHub Pages)
│  ├─ index.html · <services>/ · <categories>/ · kosmetika/ · en/ (after the English launch)
│  ├─ assets/  css · js · fonts · img
│  ├─ sitemap.xml · llms.txt · robots.txt · CNAME · 404.html
│
├─ docs/                      # Spec, build plan, audit reports
├─ .github/workflows/         # CI/CD: build, checks, deploy
└─ requirements.txt
```

The published folder holds **only what a browser downloads**. Everything it was built
from — CSS layers, SVG icons, master shots, variable font masters — lives in
`generator/sources/` and never ships.

---

## 🚀 Run locally

```bash
# 1. Dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Build the site into th.neva.beauty/ and the English draft into .preview/ (outside git)
python generator/build.py
python generator/build.py --preview

# 3. Gates: price accuracy, page quality, unit tests
cd generator && python check_prices.py && cd ..
python generator/check_content.py
python generator/check_i18n.py
pytest generator/tests -q
# the same checks on the draft: check_prices.py, check_content.py and check_i18n.py with --preview

# 4. Preview locally
python -m http.server -d th.neva.beauty 8000
# → http://localhost:8000
# draft: python -m http.server -d .preview/th.neva.beauty 8001
```

## ☁️ Deployment

Pushing to `main` triggers GitHub Actions: the workflow installs dependencies, runs
`build.py`, runs all three checks, uploads the `th.neva.beauty/` folder as an artifact
and deploys to GitHub Pages. The production domain `th.neva.beauty` is wired up
via `CNAME`.

**Translation lock.** When you edit Russian text, update the English translation in `generator/data/locales/en/` in the same change and re-lock it: `python generator/lock_translation.py en`; otherwise pytest and the draft build fail and the deploy stops. `python generator/translation_status.py en` shows what is still untranslated; the lock is not set until it reports zero problems, not counting the lock group.

**English publication order.** Until English launches, `generator/data/site.yml` holds `locales: [ru]` and `preview_locales: [en]`: the production build stays Russian and unchanged, with no switcher and no `multilingual.css` layer. English is built as a draft — `python generator/build.py --preview` puts both languages into `.preview/th.neva.beauty/`, and a separate CI step runs the same three checks over them; the draft never reaches publication. The launch is a single commit: `en` moves into `locales`, `preview_locales` becomes `[]`, and the commit takes in the whole `th.neva.beauty/` folder (`/en/`, sitemap, `llms.txt`, fonts) and `generator/data/lastmod.json`.

After the deploy a separate job tells Bing and Yandex via IndexNow which pages
changed: `indexnow.py` compares every built page with the live one (asset
fingerprints stripped) while the build is still running. To submit every sitemap
page, run the workflow manually with the `indexnow_all` box ticked.

---

## 🧭 Site content

**5 categories · 16 services · 193 price-list items · 25 pages per language (50 across two)**,
with the structure generated automatically from the taxonomy:

| Category | Services |
|---|---|
| **Hair** | Hair Services · Tokio Inkarami · Bio Perm · Keratin Treatment & Hair Botox · Davines Naturaltech Tailoring |
| **Hair Removal** | Laser Hair Removal · Electrolysis · Sugaring |
| **Device-Based Treatments** | RF Microneedling · HIFU Treatment · Tattoo & Permanent Makeup Removal · M22 Photorejuvenation |
| **Facials & Injections** | Facial Treatments · Botulinum Toxin Injections |
| **Body Contouring** | Endosphere Therapy · Professional Massage |

---

<p align="center">
  <sub>Development and design — portfolio project. Procedure photos — salon materials.</sub><br>
  <sub>Provenance of every shot is tracked in <code>generator/sources/img/CREDITS.txt</code>.</sub>
</p>
