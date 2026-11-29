---
title: Website Deployment & SEO Operations Guide
description: How to preview locally, deploy the AnimeLab website for free on Cloudflare Pages, and submit it to search engines.
---

# AnimeLab Website (`website/`)

Static VitePress (Vue 3 + TypeScript + SSG) website for **AnimeLab**, modeled on clean open-source app showcases such as `mihon.app`, with English (`/`) and French (`/fr/`) locales and full technical SEO.

## Local Development

```bash
cd website
npm install
npm run dev
```

Build and type-check production assets:

```bash
npm run typecheck
npm run build
npm run preview
```

Output is generated in `website/.vitepress/dist/` (including `sitemap.xml`, `robots.txt`, `_headers`, `og-image.png`, and pre-rendered HTML for every English and French route).

## Free Hosting on Cloudflare Pages (Recommended)

1. Push the repository (including `website/`) to GitHub.
2. Open the **Cloudflare Dashboard → Workers & Pages → Create → Pages → Connect to Git**.
3. Select the **`loeuf237/animelab`** repository and use these exact build settings:
   - **Production branch:** `main`
   - **Root directory:** `website`
   - **Framework preset:** `VitePress` (or `None`)
   - **Build command:** `npm run build`
   - **Build output directory:** `.vitepress/dist`
   - **Environment variables:**
     - `NODE_VERSION` = `22`
     - *(Optional if using a custom domain)* `SITE_URL` = `https://your-domain.example`
4. Click **Save and Deploy**. Every future push to `main` touching `website/` automatically rebuilds and publishes in ~30–60 seconds with unlimited free bandwidth and HTTP/3 SSL. The live Cloudflare Pages project is **`https://getanimelab.pages.dev`**.

### Custom Domain Note

If you attach a custom domain later, set the `SITE_URL` environment variable in Cloudflare Pages (`https://animelab.org`) and update the `Sitemap:` line in `website/public/robots.txt` so canonical links, `hreflang`, JSON-LD, and `sitemap.xml` match your custom domain.

## Search Engine Indexing Checklist

1. **GitHub Repository:** Set the repository **Website** field in About to `https://getanimelab.pages.dev` and keep descriptive GitHub Topics (`anime`, `python`, `fastapi`, `vue3`, `android`, `self-hosted`, `docker`, `aniyomi`).
2. **Google Search Console:** Add property `https://getanimelab.pages.dev` (HTML tag or Cloudflare DNS verification), submit `https://getanimelab.pages.dev/sitemap.xml`, and request indexing for `/` and `/fr/`.
3. **Bing Webmaster Tools:** Import from Google Search Console or verify `https://getanimelab.pages.dev` and submit `sitemap.xml` (this also feeds DuckDuckGo and Ecosia).
4. **Cloudflare Speed & Crawl Settings:** Keep Auto Minify / Rocket Loader disabled (VitePress already minifies and bundles JS/CSS cleanly).
