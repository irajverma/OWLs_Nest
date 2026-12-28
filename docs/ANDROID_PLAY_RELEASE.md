# OWL's Nest — Android & Google Play Release Guide

This document describes the production Android configuration, Play Store submission checklist, privacy/data-safety disclosures, signing workflow, and verified build status for `mobile/` (`com.owlsnest.nutrition`).

## 1. Application Identity & Runtime Architecture
- **Package ID (`android.package`):** `com.owlsnest.nutrition`
- **Expo App Slug:** `owls-nest`
- **Runtime Framework:** Genuine native React Native + Expo SDK 58 (`expo-router`, `expo-camera`, `react-native-svg`, `@react-native-async-storage/async-storage`) — **no WebView wrapper**.
- **Shared Source of Truth:** Connects directly to the OWL's Nest FastAPI backend (`/health/ready`, `GET /api/v1/products/{barcode}`) and displays backend `v2.0.0` provisional nutrition scores without duplicating scoring formulas on-device.
- **Website Independence:** Mobile onboarding interests (`fitness_gym`, `foodie`, `health_conscious`, `caffeine_conscious`) are stored locally in AsyncStorage to reorder the **first four post-scan insights** on mobile only. The web frontend remains completely login-free, and nutrition scores/grades never change based on user preferences.

## 2. Android Permissions Rationale
Configured in [app.json](../mobile/app.json):
- `android.permission.CAMERA`: Used strictly for live EAN-8, UPC-A (12-digit), and EAN-13 packaged-food barcode scanning via `CameraView`.
- `android.permission.INTERNET`: Required to fetch normalized nutrition reports and system readiness from the FastAPI backend.
- **Blocked Permissions:** `android.permission.RECORD_AUDIO`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`, `READ_MEDIA_IMAGES` are explicitly blocked, and `expo-camera` is configured with `"recordAudioAndroid": false`.

## 3. Google Play Data Safety & Privacy Disclosures
- **Account / Authentication:** None required. No mandatory login, user accounts, passwords, or OAuth tokens exist.
- **Camera Data:** Barcode camera frames are processed locally on-device by Google ML Kit / CameraX to extract barcode digits. Images or video streams are not stored or uploaded.
- **Network Requests:** Only scanned/entered barcode digits are transmitted to the configured OWL's Nest FastAPI backend URL.
- **Local Storage:** Selected insight preferences, recent scan summaries (barcode, product name/brand, cached headline grade), theme mode, and optional API base URL override stay local in device AsyncStorage unless cleared/uninstalled.
- **Medical / Nutrition Disclaimer:** Both onboarding and every product report surface OWL's non-clinical Provisional Metric Notice (D-015) and Open Food Facts attribution (`ODbL`).

## 4. Branding & Logo Commercial Provenance Hold
As documented in [mobile/assets/PROVENANCE.md](../mobile/assets/PROVENANCE.md) and [frontend/public/brand/PROVENANCE.md](../frontend/public/brand/PROVENANCE.md):
- Commercial publication to public Google Play / production stores using the Option B owl emblem assets remains on hold until commercial usage/trademark rights for the supplied logo reference are confirmed by the owner.

## 5. Building Signed Android Releases (`.aab` / `.apk`)

### Option A — Cloud Build via Expo Application Services (EAS Build)
`mobile/eas.json` defines three profiles:
- `development` (internal dev client APK)
- `preview` (internal distribution APK for QA devices)
- `production` (Play Store signed **Android App Bundle / `.aab`** with `"autoIncrement": true` for `versionCode`)

Run from `mobile/` with an authenticated Expo account (`npx eas login`):
```powershell
npx eas build --platform android --profile production
```
Then upload or submit to Play Console internal testing (`npx eas submit --platform android`).

### Option B — Local Gradle / Android Studio Build
Local native compilation requires **Android SDK + Android NDK + Gradle (`ANDROID_HOME`)**, which are not installed on a Node+Java-only workstation. Once Android Studio / Android SDK Platform Tools are installed:
```powershell
cd mobile
npx expo prebuild --platform android
cd android
.\gradlew bundleRelease
```
Configure `EXPO_PUBLIC_API_URL` in `.env.local` (or EAS environment secrets) to your live HTTPS FastAPI backend before building release bundles.

## 6. Play Store Pre-Submission Checklist
- [ ] Confirm Option B logo commercial usage rights (or swap `mobile/assets/*.png` before public Play release).
- [ ] Set production `EXPO_PUBLIC_API_URL` to public HTTPS FastAPI URL (`https://...`, never `http://10.0.2.2:8000` in Play production).
- [ ] Host and link a public Privacy Policy URL matching Section 3 in Google Play Console.
- [ ] Complete Play Console Data Safety, App Content (Health/Nutrition disclaimer), and Target Audience declarations.
- [ ] Build signed `.aab` (`eas build -p android --profile production`) and verify on a physical Android device via Play Internal Testing track before promoting to Production.
