# Testing a change

Use a non-production desktop session. Close the mixer app. Do not test firmware updates or record audio. A separate user account or test machine keeps the test away from existing mixer settings.

1. Run `python3 -m unittest discover -s tests -v`. Check `udevadm verify ./70-rodecaster-duo.rules` when a recent udev is available.
2. Run `python3 duo.py doctor` and confirm the reported USB ID, permissions and DXVK path. Test an unprivileged user account.
3. Test a clean install from the official Windows ZIP. Record the actual MSI version and SHA-256 for a version update. Do not commit the download.
4. Start the app from the desktop menu. Confirm the Duo shows its firmware, responds to clicks, opens channel controls and repaints after a minimize/restore cycle. Leave settings unchanged.
5. Close the app and run install a second time. Check for one working menu entry and three matching DXVK files.
6. With the app closed, uninstall and verify that the menu entry disappears, the backup remains and unrelated Wine folders are unchanged. Remove a test-only USB rule only if you created it.

Report which steps ran on hardware. Automated tests cover deployment logic and simulated installer behavior. They cannot establish compatibility with new hardware or firmware.

## Release checklist

- Keep the supported USB ID narrow. Recheck fonts, directory layout and graphics libraries for new application releases.
- Review any change to the download URL or expected MSI hash against a fresh official download.
- Use a Git archive of reviewed source files for releases. Do not publish a working Wine environment or a repackaged Windows application.
