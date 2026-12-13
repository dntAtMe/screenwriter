# itch.io

Screenwriter is also published on itch.io: <https://dntatme.itch.io/screenwriter>. This folder holds the page material and the upload script.

- `cover.png` — the page's cover image (630 × 500). Screenshots: `docs/images/*.png`.
- `description.md` — the page text.
- `push.sh` — uploads a release's downloads with [butler](https://itch.io/docs/butler/), one channel per
  platform (`macos-arm64`, `macos-intel`, `windows-x64`, `windows-x64-portable`, `linux-x86_64`).

## Setup (once)

1. On itch.io, create the project: **Kind of project: Downloadable**, classification **Tools**.
2. Create an API key: itch.io → **Settings → API keys → Generate new API key**.
3. Add it to the GitHub repo as the secret `BUTLER_API_KEY` (paste it when asked):

   ```bash
   gh secret set BUTLER_API_KEY --repo dntAtMe/screenwriter
   ```

4. Tell the workflows which itch.io project to upload to (your itch.io username / the project's URL name):

   ```bash
   gh variable set ITCH_GAME --repo dntAtMe/screenwriter --body "dntatme/screenwriter"
   ```

From then on, every release (`git tag vX.Y.Z`) is uploaded to itch.io as well as GitHub. To upload an
existing release: **Actions → itch.io → Run workflow**, with its tag (e.g. `v1.1.0`).
