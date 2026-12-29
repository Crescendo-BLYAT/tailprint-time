# Putting TailPrint Time on Google Play

The file to upload is `dist\play\<version>\TailPrintTime-<version>-play.aab`. `Release-G.cmd` builds it.
Menu names are from Google's help pages as of December 2026.

## Before you start

Merge the Google Play pull request, so the privacy policy link works.

## 1. Create the app

Play Console → **Create app**. Name `TailPrint Time`, app (not game), free. Accept the declarations.

## 2. Give Play your own signing key, before anything is released

This is what lets the GitHub APK and the Play app install over each other. **It can't be changed after an open testing or
production release**, and by default Google makes its own key.

1. Open **Protected with Play → Play Store distribution → Go to Play app signing & Protected with Play → Play Store
   protection → Manage Play app signing → Change key**.
2. Choose **Provide a copy of your app signing key**.
3. Download the **PEPK tool** and the encryption key that page offers.
4. Run `powershell -ExecutionPolicy Bypass -File tools\play-keystore.ps1` to get `tailprint.jks`.
5. Run the PEPK command **exactly as the page shows it**, with keystore `tailprint.jks` and alias `tailprint`. Upload the
   file it makes.
6. Delete the `tailprint-play-key` folder on your Desktop, and PEPK's output.

Check: the app signing certificate's SHA-256 shown in Play Console must start `67:06:E0:81` and end `24:56:A2`.
If it doesn't, stop before releasing.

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
