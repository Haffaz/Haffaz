# Setting up your profile

This replaces the contents of your `Haffaz/Haffaz` repo (the one GitHub shows on your profile).

1. Copy everything from this folder into `Haffaz/Haffaz`, including the hidden `.github` folder, and push to `main`.
2. The **Update profile** action runs on that push. It adds stars, language and the latest version to each card, and fills in "Recently shipped" from your Switchboard and Tuck releases. After that it runs every 6 hours, and you can start it by hand from the Actions tab. It only commits when something changed.
   If its push is refused, go to the repo's Settings → Actions → General → Workflow permissions and choose "Read and write permissions".

Editing later:

- **Card text** (pitch, platform line, install hint, status): `profile.json`. The cards are regenerated from it, so don't edit the SVGs by hand.
- **Intro, links, "now →" line**: `README.md`, anywhere outside the `<!-- … -->` markers.
- **Another project**: add an entry to `projects` in `profile.json`, with a 96 px PNG icon in `assets/icons/`.
- **Instant updates on release**: see `extras/notify-profile.yml`.
- **Try it locally**: `python3 scripts/build_profile.py` (add `--offline` to skip the GitHub API). Needs only Python 3.
