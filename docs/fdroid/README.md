# F-Droid

Checked against F-Droid's [inclusion policy](https://f-droid.org/docs/Inclusion_Policy/) and
[quick start guide](https://f-droid.org/docs/Submitting_to_F-Droid_Quick_Start_Guide/) on 25 December 2026.
Read them again before submitting.

## Ready
- GPL-3.0-or-later `LICENSE`.
- No non-free libraries in the Android app (the Google QR scanner was replaced with ZXing).
- Store text, icon and changelog in `fastlane/metadata/android/en-US/`.
- Draft recipe: `com.crescendotime.tailprinttime.yml` in this folder.

## Still to do
- **Age:** the policy asks for 6 months of active public development (from late December 2026, so late June 2027),
  unless the app is shown to have users.
- Publish a release that contains the ZXing scanner, then fill in the recipe's version and commit.
- Add phone screenshots in `fastlane/metadata/android/en-US/images/phoneScreenshots/`.
- For every release add `changelogs/<versionCode>.txt` (500 characters at most).
- Submit as a merge request to fdroiddata (only with the owner's go-ahead).

## Reviewers may raise
- The PayPal, Ko-fi and Reddit logos are trademarks, not free artwork. Plain text buttons would avoid the question.
- F-Droid advises an application ID from a domain you own; check that this holds for `com.crescendotime`. Changing the ID makes
  it a different app for people who already installed it.

## Signing
By default F-Droid signs with its own key, so its app cannot update an APK installed from GitHub.
To ship your own signature instead, make the build [reproducible](https://f-droid.org/docs/Reproducible_Builds/)
and add `Binaries` and `AllowedAPKSigningKeys` to the recipe.
