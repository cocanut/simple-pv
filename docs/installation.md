# Installation

The Marketplace (formerly HACS) only installs from **public** GitHub
repositories. While this repository is private, install manually.

## Marketplace (public repository)

1. Home Assistant: **Settings → Marketplace**.
2. Menu (⋮, top right) → **Custom repositories**.
3. Repository `https://github.com/cocanut/simple-pv`, type **Integration**, **Add**.
4. Open the repository in the list and select **Download**.
5. Restart Home Assistant.
6. **Settings → Devices & services → Add integration**, search for "OpenEMS".

Updates appear under **Settings → Updates** whenever a new GitHub release is
published. Install the update, then restart Home Assistant.

## Manual

1. Copy the folder `custom_components/simple_pv` to
   `/config/custom_components/simple_pv` on your Home Assistant.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration**, search for "OpenEMS".

To update, replace the folder and restart again.

## Removal

Delete the integration under **Settings → Devices & services**, then remove it in
the Marketplace (or delete the folder) and restart.
