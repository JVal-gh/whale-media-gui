# Project working guidelines

These guidelines apply to every change in Whale Media GUI.

1. **Visual consistency.** Preserve the main menu's layout system across existing and new screens: margins, alignment, tile dimensions, typography, colors and interaction states. Keep shared values centralized so a change does not cause menus to drift apart.
2. **Accessible input.** Make every screen usable with an Xbox controller, keyboard and mouse. Define a visible focus state, predictable directional navigation, and equivalent actions for opening, confirming, cancelling and returning. Verify focus transitions, including overlays and dialogs.
3. **Reusable UI.** Implement shared elements and behavior as reusable components or methods. In particular, keep the on-screen keyboard, status indicators and shortcut notices consistent wherever they appear.
4. **Verification on the NUC.** Before declaring a UI change complete, check it in the test VNC session `:2` and verify the affected navigation and visuals. Do not interrupt or modify the physical session `:0`. If `:2` is unavailable, report that verification is pending.
5. **Recovery.** Before deploying a significant UI or system change, preserve the current working state and provide a practical rollback path. Keep existing user settings and data intact.
6. **Release completeness.** When publishing a new version, update the application version, `CHANGELOG.md`, `README.md`, `README.es.md`, and any affected installation or dependency documentation. Publish the matching Git tag and GitHub release with accurate notes in both languages.

Follow the user's latest explicit instructions whenever they refine these guidelines.
