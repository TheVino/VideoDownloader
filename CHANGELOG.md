# Changelog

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
