# OMOR CYBER APK BUILDER BOT

Telegram bot hosted on Railway. It accepts one HTML file, asks for app name and version, triggers GitHub Actions to build an installable Android WebView APK, then returns the APK in Telegram.

## Important architecture
Railway hosts the Telegram bot. GitHub Actions performs the Android SDK/Gradle build because installing and running the full Android build toolchain inside a small Railway service is unreliable.

## Setup
1. Create a private GitHub repository and upload all files in this project.
2. In GitHub repository Settings → Actions → General, allow Actions and read/write workflow permissions.
3. Create a GitHub Personal Access Token with repository Contents read/write and Actions read/write permissions.
4. Deploy this repository to Railway as a service.
5. Add Railway variables:
   - `BOT_TOKEN`: token from @BotFather
   - `GITHUB_TOKEN`: GitHub token
   - `GITHUB_REPOSITORY`: `YOUR_USERNAME/YOUR_REPOSITORY`
   - `GITHUB_BRANCH`: `main` (or your default branch)
   - `CHANNEL_USERNAME`: `@fishing8886`
   - `CHANNEL_URL`: `https://t.me/fishing8886`
6. Add the Telegram bot as an administrator in `@fishing8886` so membership verification can work.
7. Deploy/redeploy. Send `/start` to the bot.

## Notes
- The HTML file is bundled locally in an Android WebView. Remote internet access from the page requires the user's device to have internet.
- This project builds a debug APK signed with the standard Android debug key. It is installable for testing, not suitable as a production Play Store release.
- The same application ID is used for every build (`com.omorcyber.htmlbuilder`). Keep version numbers increasing when updating the same app.
- Only upload HTML files you own or have permission to package. Do not upload unknown/untrusted HTML: a page can contain scripts and external links.
- The bot stores the latest HTML per Telegram user in the GitHub repository under `uploads/<user_id>/index.html`. Use a private repository.
- Do not share your bot token or GitHub token with anyone.
