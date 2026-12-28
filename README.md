# TubeSaver

## Build the APK with GitHub
1. Upload all files to the root of a repository, including `.github/workflows/apk.yml`.
2. Open Actions > Build APK > Run workflow (the first run takes a while).
3. Download the `TubeSaver-apk` artifact and install it.

## Build on Linux / WSL
Download `MaterialIcons-Regular.ttf` from github.com/google/material-design-icons (font folder) into this folder. Also download Google Sans from fonts.google.com (OFL license) and save the regular/variable TTF here as `GoogleSans.ttf`, then:

    pip install buildozer cython==0.29.37
    buildozer android debug

## Run on PC
    pip install kivy yt-dlp certifi pillow
    python main.py

## Limitations
- There is no JavaScript runtime, so some videos show fewer qualities or fail.
- Use Check to see qualities (up to 4K). 2K/4K saves as WebM and needs Android 10+. No MP3.
- Keep the app open while downloading.
- If YouTube changes break downloads, rebuild to get the latest yt-dlp.
- Only download your own videos or ones you have permission for. YouTube's terms do not generally allow downloading.
