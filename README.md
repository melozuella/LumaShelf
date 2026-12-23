# LumaShelf · A Windows library for your films and series

Turn folders of video files into a poster wall. Choose a film, jump back into a half-watched episode or build a collection for the weekend. LumaShelf keeps your library on your PC. The interface is in Turkish.

**[Download LumaShelf 0.1.0 for Windows](https://github.com/melozuella/LumaShelf/releases/download/v0.1.0/LumaShelf-0.1.0.zip)** · [Türkçe kurulum](#kurulum) · [MIT](LICENSE)

![LumaShelf home with fictional titles and original poster art](docs/home.png)

## Watch on your terms

- Add a film file or scan a season folder. Preview the episode matches before saving.
- Resume playback, rate titles and arrange your own shelves.
- Select an embedded subtitle track or bring an SRT or WebVTT file.
- Edit artwork and episode details manually or look them up online.

![Movie posters in the library](docs/movie.png)

## Windows setup

This is a source distribution with a Windows launcher. Install [Python 3.13 x64](https://www.python.org/downloads/windows/) with Python on PATH. For media analysis and thumbnail generation, install [FFmpeg and ffprobe](https://ffmpeg.org/download.html) on PATH.

Extract the entire ZIP to a writable folder and double-click **LumaShelf.cmd**. First launch downloads Python packages from PyPI into a private .venv folder. Keep the folder together. The app stores its database, artwork and playback history under data next to main.py. Back up that folder before replacing the application. Do not share it.

## Kurulum

Windows için [Python 3.13 x64](https://www.python.org/downloads/windows/) kurarken PATH seçeneğini işaretle. Video analizi ve küçük resimler için ffmpeg ve ffprobe da PATH üzerinde olmalı.

1. ZIP dosyasını yazma iznin olan bir klasöre çıkar.
2. **LumaShelf.cmd** dosyasına çift tıkla. İlk çalıştırmada internet gerekir. Başlatıcı uygulamaya özel bir Python ortamı kurar.
3. **Video ekle** ile bir film veya sezon klasörü seç. Bölüm eşleşmelerini kaydetmeden önce kontrol et.

Kütüphanen, görsellerin ve izleme geçmişin uygulama klasöründeki **data** dizininde saklanır. Bu klasörü paylaşma. Sürüm değiştirirken önce yedekle.

![Film details for a fictional film](docs/detail.png)

## Privacy and network use

No account, API key, remote playback server or telemetry is required. Local playback uses your own files. Online metadata searches send queries to TVmaze, Apple iTunes or IMDb and may fetch artwork from their image hosts. Soundtrack searches can contact iTunes, MusicBrainz and TVmaze. Automatic soundtrack lookup is off by default. Links to music services open in your browser.

Çevrimiçi arama yaparsan içerik adları ve sorgular ilgili kataloglara gönderilir. Otomatik müzik araması başlangıçta kapalıdır. Bu sürümde uzaktan erişim sunucusu yoktur.

## Development

From the extracted directory, with Python 3.13 installed, run these commands in PowerShell.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe main.py
~~~

This repository is a read-only release snapshot. The screenshots use a fictional demo library. No films, user data or prebuilt executables are included.

## Credits

Application code and original artwork are under the [MIT license](LICENSE). Manrope is distributed under its [SIL Open Font License](assets/OFL-Manrope.txt). Separately installed dependencies retain their own licenses. [TVmaze data](https://www.tvmaze.com/api#licensing) is available under CC BY-SA. Other catalog content belongs to its respective providers.
