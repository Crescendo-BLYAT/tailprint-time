# Putting TailPrint Time on Google Play

The file to upload is `dist\play\<version>\TailPrintTime-<version>-play.aab`. `Release-G.cmd` builds it.
Menu names are from Google's help pages as of December 2026.

## Before you start

Merge the Google Play pull request, so the privacy policy link works.

## 1. Create the app

Play Console → **Create app**. Name `TailPrint Time`, app (not game), free. Accept the declarations.

## 2. Signing: let Google make its own key

There is nothing to change in Play Console: a new app gets a Google-generated app signing key by default. `Release-G.cmd`
signs the `.aab` with your permanent key, and the first upload makes that your **upload key**. Keep using it.

So the Play app and the GitHub APK have the same package name but different signatures. **Neither installs over the
other.** To switch, uninstall one, install the other, and pair again.

Because the GitHub APK is signed with a different key from Play's, add your key to the package name, or Android may
refuse to install the GitHub APK where developer verification is enforced:

1. Play Console → **Android developer verification** → **Package names** → `com.crescendotime.tailprinttime`.
2. Enter this SHA-256 certificate fingerprint and select **Add key**:
   `67:06:E0:81:38:0C:37:1B:2D:B0:F0:B1:E9:29:3F:A8:2B:C8:2C:52:EB:49:D2:62:FA:5E:F6:47:29:24:56:A2`
3. If it asks for proof of ownership, it gives you a snippet to put in an APK signed with that key
   ([Google's steps](https://support.google.com/googleplay/android-developer/answer/16762301)).

## 3. Store listing

Copy the text from [listing.md](listing.md). Upload `icon-512.png`, `feature-graphic.png` and the pictures in
`screenshots/`.

## 4. App content (Monitor and improve → Policy and programs → App content)

These are suggested answers; you are the one declaring them.

| Item | Answer |
| --- | --- |
| Privacy policy | the link in listing.md |
| Ads | No |
| App access / sign-in details | No login. In the notes: printing needs the free TailPrint Time server on the user's own computer |
| Data safety | No data collected, none shared. Documents go only to the user's own computer |
| Target audience | 18 and over |
| Content rating | Answer the questionnaire; it is a utility with none of the listed content |

## 5. Test, then production

A personal developer account created after 13 November 2023 needs a **closed test with at least 12 testers opted in for
14 days in a row**, and only then **Dashboard → Apply for production** (review usually takes 7 days or less).

Testing → Closed testing → create a release → upload the `.aab` → add your testers' emails → send them the opt-in link.

## Later updates

Add the new version to `CHANGELOG.md`, run `Release-G.cmd`, upload the new `.aab`. Every upload needs a new version
number. The app also hears of new versions from GitHub, so upload to Play at about the same time as `Release.cmd`.

## If a reviewer rejects the tip button

Google's Payments policy explainer says a tip needs no Play billing when 100% goes to the creator and it unlocks nothing
([source](https://support.google.com/googleplay/android-developer/answer/10281818)). Appeal with that, and keep the Ko-fi
page free of perks, memberships or shop items.
