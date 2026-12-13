# Build

Three text files that turn this design system into the profile's images.

- `export_svgs.py` draws every image with `components/bundle.js` in headless Chromium and writes standalone SVGs: colours resolved to the theme's hex values, fonts subset to the image's own characters and embedded, so GitHub's `<img>` needs nothing else. Run it once for all 18 files; the daily Action runs it with `--only 05-numbers,06-garden`.
- `fetch_contributions.py` reads the contribution calendar from GitHub's GraphQL API and writes `data.json` (`numbers` for the dance card, `days` for the garden).
- `profile-images.yml` is the GitHub Action that runs both every day and commits the two live images.

Never hand-edit an exported SVG: change the bundle or the tokens and export again.
