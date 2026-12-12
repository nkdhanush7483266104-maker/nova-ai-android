# Nova AI Android App (APK Project)

This folder contains a standalone Android Studio / Gradle project that packages **Nova Personal AI Assistant** as a native Android `.apk` (`com.nova.assistant`).

## What Works Standalone on Android
- Launches installed Android apps directly (Instagram, YouTube, WhatsApp, Gmail, Spotify, Maps, etc.) or opens websites via Android `Intent`s
- Native Android voice input (`RecognizerIntent`) and Text-to-Speech (`TextToSpeech`) for **🎧 Hands-Free** mode
- Direct API calls via `AndroidBridge.httpRequest` (no CORS issues) to **Google Gemini**, **OpenAI / Groq / DeepSeek / OpenRouter**, **Anthropic Claude**, and **Ollama**, plus **Built-in Mode**
- Local `localStorage` persistence for chats, tasks, notes, reminders, and settings

## How to Build the `.apk`

### Option A: Android Studio (Recommended)
1. Open `android-app/` in **Android Studio**.
2. Click **Build > Build Bundle(s) / APK(s) > Build APK(s)**.
3. Output APK: `app/build/outputs/apk/debug/app-debug.apk`.

### Option B: Command Line (JDK 17 + Android SDK + Gradle 8.5)
```bash
cd android-app
gradle assembleDebug
adb install app/build/outputs/apk/debug/app-debug.apk
```

### Option C: GitHub Actions (No Local Android SDK Needed)
Push this repository to GitHub and run the **Build Android APK** workflow (`.github/workflows/build-apk.yml`) to download `NovaAI-debug-apk`.
