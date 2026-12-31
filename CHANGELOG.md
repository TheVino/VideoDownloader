# Changelog

## 2.0.1

- The outline of the interface shows again while the app opens. In 2.0.0 the window stayed empty until the interface was ready.
- Downloads and the rest of the app keep working while the window to choose a folder is open. In 2.0.0 they stopped until you closed it.

## 2.0.0

The app was rewritten in Rust (Tauri). It looks and works the same, and keeps your settings, history and queue.

- It opens much faster and uses less memory: about 105 MB when idle, instead of about 185 MB, on the PC where it was measured.
- The part that needs Python (yt-dlp) runs only while it is needed, and closes after a minute without work.
- New "Updates" option: it checks if there is a newer version and opens the download page.
- The preview of a YouTube link appears faster: it skips a step that is only needed to download.
- If you close the app while it evens out the volume of a download, the file is no longer lost.
- If YouTube refuses the subtitles in one language, you still get the others. Before, you got none.
- Conversions run at low priority, so they no longer slow down the rest of the PC.
- In the Task Manager, everything the app opens has its name and icon, except the WebView2, which is part of Windows.

## 1.0.4

- A light sweeps across the outline shown while the app opens, so it no longer looks frozen. It stays still if animations are turned off in Windows.

## 1.0.3

- The window opens where you left it, with the same size. Before, Windows placed each new one a little lower and to the right.
- The interface appears all at once: texts, options and the list no longer wait for the thumbnails.
- While the window engine starts, the outline of the interface is shown instead of an empty window.

## 1.0.2

- Opening the app right after closing it works on the first click. Before, the closed app stayed in memory for about five seconds and the click did nothing.
- Closing takes a fraction of a second, and opening is a little faster.

## 1.0.1

- The app pinned to the taskbar no longer opens as a second item with a blank icon.
- One process less in the Task Manager: the WebView2 crash reporter ends as soon as the window opens.

## 1.0.0

First release as a Windows program that needs no Python.

- Downloads with a queue: up to three at a time, with pause, resume and priority. The queue survives closing the app.
- Video in the best quality available, or audio in M4A or MP3. Part of a video, whole playlists, chapters and subtitles.
- Search, preview before downloading, and watching without downloading.
- Player with clips, GIF, picture of the frame and loop. It remembers where you stopped.
- Mini-player on top of other windows and borderless games, with opacity, click-through mode and global shortcuts.
- Followed channels and playlists, and a browser button.
- ffmpeg and deno are included, and yt-dlp updates by itself.
- Portuguese (pt-BR) and English, in the app and in the installer.

Known limits:

- Games in exclusive fullscreen hide the mini-player.
- Videos that need a login, a purchase or DRM are not supported.
