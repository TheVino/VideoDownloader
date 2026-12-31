# Video Downloader

A simple way to find videos and keep a copy on your PC, with a queue, a player and a mini-player that stays on top of other windows, even games. It has no ads, no pop-ups and no fake download buttons, and it is not made to make money. For Windows, built with Rust ([Tauri](https://tauri.app/)) and [yt-dlp](https://github.com/yt-dlp/yt-dlp).

**Only download your own content, or content you have permission to download.** Respect copyright and the terms of each site. Video Downloader is an independent project: it uses yt-dlp, which is a separate project with its own authors, and is not affiliated with any video site.

<img src="docs/images/main-window.png" width="620" alt="Main window with the queue: one download in progress, one finished and one paused">

<img src="docs/images/preview.png" width="440" alt="Preview of a pasted link, with title, channel and length">
<img src="docs/images/mini-player.jpg" width="480" alt="Mini-player with the video title, buttons, progress, volume and opacity">

## What it does

- Paste or drag links, one per line, or type a name to search YouTube. A preview shows the title, channel and length before you download.
- Up to three downloads at a time. You can pause, resume and choose what comes next. Closing the app does not lose the queue.
- Video up to the best quality available, or only the audio in M4A or MP3. You can also take only a part, a whole playlist, one file per chapter, or subtitles.
- A mini-player that stays on top of other windows, with adjustable size and opacity. In click-through mode (Ctrl+Alt+O) the clicks go to the game behind it.
- Watch without downloading: the video plays in the mini-player straight from the site.
- In the player: save a clip, make a GIF, save a picture of the frame, loop a part. The app remembers where you stopped.
- Shrink a file to fit a size limit, to send it in a chat.
- Follow channels and playlists: their new videos are downloaded when you open the app.
- A browser button (extension or bookmark) that sends the page you are on to the app.
- In Portuguese (pt-BR) or English. On the first run it is Portuguese if Windows is in Portuguese, otherwise English.

It works with the sites that yt-dlp supports. What changed in each version: [CHANGELOG.md](CHANGELOG.md).

## Download

Open the [latest release](https://github.com/TheVino/VideoDownloader/releases/latest) and download one of these files:

| File | Pick it if |
|---|---|
| `VideoDownloader_x.y.z_x64-setup.exe` | You want a normal install, with a Start menu entry and an uninstaller. Recommended for most people. |
| `VideoDownloader_x.y.z_x64-portable.zip` | You prefer not to install anything. Unzip the whole folder and run `Video Downloader.exe`. |

Both run the same program. You do not need Python, ffmpeg or anything else: it is all inside. It is tested on Windows 11 and needs the WebView2 runtime, which Windows 11 already includes. It needs no administrator rights.

### "Windows protected your PC"

Windows shows this blue screen for programs that have no paid code-signing certificate, and this free project has none. It does not mean a virus was found. Click "More info", then "Run anyway". It usually appears only the first time you open the file.

### Can I trust the file? (optional)

The app has no account, no ads and no usage tracking. It connects to:

- the sites of the links you paste, the searches you make and the channels you follow;
- [PyPI](https://pypi.org/project/yt-dlp/), once each time you open and use the app, to get a newer yt-dlp. Sites change often and an old yt-dlp stops working. The app checks the SHA256 that PyPI publishes before it uses the file. The code is in [engine/ytdlp.py](engine/ytdlp.py);
- GitHub, only when you open "Updates", to see if there is a newer version. The app never downloads or installs it by itself;
- [SponsorBlock](https://sponsor.ajay.app/), only if you turn on "Skip sponsors".

When you return to its window, the app looks at the clipboard to offer the link you copied. What it reads stays on your PC.

The release files are built by GitHub's servers from this repository, not on the author's PC. You can check this yourself:

1. **The file is exactly the one published here.** Open PowerShell in the folder where you saved it and run:

   ```powershell
   Get-FileHash .\VideoDownloader_2.0.1_x64-setup.exe
   ```

   Compare the long code it prints with the line for the same file in `SHA256SUMS.txt` on the release page. Upper or lower case does not matter. If one character differs, do not run the file.

2. **GitHub built the file from this code** (for people who use the [GitHub CLI](https://cli.github.com/)):

   ```
   gh attestation verify VideoDownloader_2.0.1_x64-setup.exe --repo TheVino/VideoDownloader
   ```

Both checks work the same way for the `.zip`.

### Removing it

- **Installer:** use "Add or remove programs".
- **Portable:** close the app and delete the folder. If you used the browser button, the entry `HKEY_CURRENT_USER\Software\Classes\videodownloader` stays in the registry and does nothing without the app.

Your videos are never deleted. Settings, history and the updated yt-dlp are stored in `%USERPROFILE%\.videodownloader`. If you do not want them, delete that folder.

## Known limits

- Games in exclusive fullscreen hide the mini-player, because Windows allows no other window there. Borderless fullscreen works.
- When a site changes, downloads from it may fail until yt-dlp has a fix. The app gets the fix by itself soon after you start using it.
- Videos that need a login, a purchase or DRM are not supported.
- A saved clip can start a few seconds before the mark, because it is cut without converting the video again. A GIF starts exactly at the mark.
- The window has its own title bar, so dragging it to the edge of the screen does not snap it.
- In the Task Manager the app shows four processes: the app and the WebView2 that draws its windows, which is part of Windows and keeps Microsoft's name. Three more appear only while they work: Engine (yt-dlp), Media (ffmpeg) and Script (deno, which yt-dlp uses for some sites). They have the app's name and icon, and because of that deno no longer has its publisher's digital signature.

## Build from source

Requirements: [Rust](https://rustup.rs/), Python 3.13 and, for the installer, [Inno Setup 6](https://jrsoftware.org/isinfo.php). One of the tests also uses Node.js.

```
python -m venv .venv
.venv\Scripts\pip install -r engine\requirements.txt pyinstaller
.venv\Scripts\python tools\build.py --bin     # ffmpeg and deno, once
.venv\Scripts\python test_app.py              # tests of the download engine and the interface
.venv\Scripts\python tools\build.py           # release files in dist\
cd src-tauri
cargo test                                    # tests of the app
cargo run                                     # run
```

How the code is organized and why (in Portuguese): [docs/arquitetura.md](docs/arquitetura.md).

## License

The code is [MIT](LICENSE). The release files also include programs and libraries with their own licenses, among them ffmpeg and mutagen (GPL), deno (MIT), yt-dlp (Unlicense) and the Chakra Petch font (OFL). Their texts are in the `licenses` folder of the app.

The films in the images are from the [Blender Foundation](https://video.blender.org/), under [CC BY](https://creativecommons.org/licenses/by/4.0/): Caminandes 3: Llamigos, Big Buck Bunny, Spring and The Daily Dweebs.
