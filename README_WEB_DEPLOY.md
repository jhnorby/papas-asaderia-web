# Publish Papa's Asaderia on the web

This project is a `pygame` game. The simplest way to make it playable in a browser is to package it with **pygbag** and host the generated static files.

## What changed
- `main.py` was converted to an `asyncio` game loop so it can run in the browser with pygbag.
- Audio init is now tolerant of browser/mobile environments.
- A GitHub Pages workflow was added at `.github/workflows/deploy-pages.yml`.

## Fastest path: GitHub Pages

1. Create a new GitHub repository.
2. Upload **all files from this folder** to the repository root.
3. In GitHub, go to **Settings -> Pages**.
4. Under **Build and deployment**, choose **GitHub Actions**.
5. Push to `main`.
6. Wait for the workflow named **Deploy game to GitHub Pages** to finish.
7. Your game will be live at:
   - `https://YOUR-USERNAME.github.io/YOUR-REPO-NAME/`

## Build locally first (recommended)

Install pygbag:

```bash
python -m pip install --upgrade pip
python -m pip install pygbag
```

From the project folder, build:

```bash
python -m pygbag --build .
```

Test locally:

```bash
python -m pygbag .
```

Generated site files will be in:

```text
build/web
```

## Other hosting options
You can upload `build/web` to any static host, including:
- Netlify
- Vercel
- Cloudflare Pages

## Itch.io option
If you want a game portal instead of a plain site, you can create a web build archive:

```bash
python -m pygbag --build --archive .
```

That creates a web archive suitable for upload to itch.io.

## Notes
- Browser builds can behave slightly differently from desktop pygame builds.
- Mouse interactions should translate well, but you should test drag/drop and performance after the first build.
- If something breaks in the browser, the first place to check is the browser console and the GitHub Actions build log.
