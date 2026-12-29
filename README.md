<p align="center">
  <img src="https://raw.githubusercontent.com/RavanaYogan/yogan-toolz/main/frontend/public/brand/yogan-toolz-mark.png" alt="YOGAN-Toolz logo" width="96">
</p>

# YOGAN-Toolz MCP Server: 50 local PDF, image, video and audio tools for any MCP client

<!-- mcp-name: io.github.RavanaYogan/yogan-toolz-mcp -->

**A free, private, local MCP server: let any AI agent merge, compress and convert
PDFs, edit images, trim videos and cut audio on your own computer, with no uploads.**

[![PyPI](https://img.shields.io/pypi/v/yogan-toolz-mcp.svg)](https://pypi.org/project/yogan-toolz-mcp/)
[![Python versions](https://img.shields.io/pypi/pyversions/yogan-toolz-mcp.svg)](https://pypi.org/project/yogan-toolz-mcp/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/RavanaYogan/yogan-toolz-mcp/blob/main/LICENSE)
[![CI](https://github.com/RavanaYogan/yogan-toolz-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/RavanaYogan/yogan-toolz-mcp/actions/workflows/ci.yml)
[![MCP Registry](https://img.shields.io/badge/MCP%20Registry-yogan--toolz--mcp-blue.svg)](https://registry.modelcontextprotocol.io/v0/servers?search=yogan-toolz-mcp)
[![GitHub stars](https://img.shields.io/github/stars/RavanaYogan/yogan-toolz-mcp?style=social)](https://github.com/RavanaYogan/yogan-toolz-mcp/stargazers)
[![Built on YOGAN-Toolz](https://img.shields.io/badge/Built%20on-YOGAN--Toolz-c62828.svg)](https://github.com/RavanaYogan/yogan-toolz)

**yogan-toolz-mcp** is a free, open-source [Model Context Protocol](https://modelcontextprotocol.io)
server that gives Claude Desktop, Claude Code, Cursor, VS Code and any other MCP client **50 file
tools**: merge, split, compress, repair, protect and unlock PDFs, convert PDF to JPG and JPG to PDF,
resize, compress, convert, crop, upscale and clean up images, remove image backgrounds, turn video
into GIF, trim, compress, convert and merge videos, cut, merge and fade audio, zip folders, and more.

It is the [YOGAN-Toolz](https://github.com/RavanaYogan/yogan-toolz) toolkit, the same processors that
power [yogan-toolz.vercel.app](https://yogan-toolz.vercel.app), packaged for AI agents.

**Quick start:** see [Configure your MCP client](#configure-your-mcp-client).

## What you can ask

Once it is connected, just ask your AI assistant in plain words. For example:

- "Merge these three PDFs into one and compress it under 5 MB."
- "Convert `~/Downloads/report.pdf` to JPG images, one per page."
- "Put every photo in `~/Pictures/receipts` into one PDF."
- "Remove the background from `logo.png`."
- "Upscale this photo 4x and reduce the noise."
- "Turn the first 10 seconds of `clip.mp4` into a looping GIF."
- "Compress this video for WhatsApp and extract the audio as MP3."
- "Cut the first 30 seconds out of this song and fade it out."
- "Password-protect `contract.pdf`."

The assistant picks the right tool, runs it on your computer and tells you where the new file is.

## Why use it

- **Local and private.** Every tool runs on your own computer. Your PDFs, photos and videos are never
  uploaded anywhere. The only exception is the three social downloaders, which you call on purpose.
- **Free and open source.** MIT licensed. No account, no API key, no watermark, no daily limit.
- **Agent friendly.** Each tool takes local file paths, writes a new file next to the input, never
  overwrites anything, and returns a structured result: `output_path`, `page_count`, `file_count`
  and `details` such as the size before and after.
- **Every output checked.** Each result is reopened and validated (PDF, image, video, audio or ZIP)
  before the tool reports success, so an agent never hands you a broken file.
- **Batteries included.** PDF work uses pypdf, pikepdf (qpdf) and PDFium; images use Pillow,
  pillow-heif and OpenCV; video and audio use the static ffmpeg binary bundled by imageio-ffmpeg. No
  system packages to install.

## Install

The quickest way is [uv](https://docs.astral.sh/uv/), which runs the server without a manual install:

```bash
uvx yogan-toolz-mcp --version
```

Or install it with pip (Python 3.12 or newer):

```bash
pip install yogan-toolz-mcp
yogan-toolz-mcp --help
```

The server speaks MCP over stdio. You do not run it yourself: your MCP client starts it.

## Configure your MCP client

### Claude Desktop

Open **Settings > Developer > Edit Config**, or edit `claude_desktop_config.json` directly
(macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`, Windows:
`%APPDATA%\Claude\claude_desktop_config.json`), and add:

```json
{
  "mcpServers": {
    "yogan-toolz": {
      "command": "uvx",
      "args": ["yogan-toolz-mcp"]
    }
  }
}
```

Restart Claude Desktop. If Claude cannot find `uvx`, use its full path (run `which uvx` or
`where uvx`).

### Claude Code

```bash
claude mcp add yogan-toolz --scope user -- uvx yogan-toolz-mcp
```

With a folder allowlist:

```bash
claude mcp add yogan-toolz --scope user -e YOGAN_TOOLZ_MCP_ALLOWED_DIRS=$HOME/Documents -- uvx yogan-toolz-mcp
```

### Cursor

Add to `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project):

```json
{
  "mcpServers": {
    "yogan-toolz": {
      "command": "uvx",
      "args": ["yogan-toolz-mcp"]
    }
  }
}
```

### VS Code

Add to `.vscode/mcp.json` in your workspace, or run **MCP: Open User Configuration** for all
workspaces:

```json
{
  "servers": {
    "yogan-toolz": {
      "type": "stdio",
      "command": "uvx",
      "args": ["yogan-toolz-mcp"]
    }
  }
}
```

### Any other MCP client

Run `uvx yogan-toolz-mcp` (or `yogan-toolz-mcp` after `pip install`) as a stdio server. Add
`--log-level DEBUG` for more detail on stderr.

## Tools

All tools take **absolute paths** (`~` is expanded) and accept an optional `output_path`, which may
be a file name or an existing folder. By default the result is written next to the (first) input.
An existing file is never overwritten: ` (1)`, ` (2)` and so on is added to the name instead.

### PDF tools (15)

| Tool | What it does | Default output |
| --- | --- | --- |
| `merge_pdfs` | Combine 2 to 100 PDFs in order | `merged.pdf` |
| `split_pdf` | Split by page ranges, every page, or every N pages | `{name}_split.pdf` or `.zip` |
| `remove_pages` | Delete selected pages | `{name}_edited.pdf` |
| `extract_pages` | Copy selected pages to a new PDF | `{name}_extracted.pdf` |
| `organize_pdf` | Reorder and drop pages | `{name}_organized.pdf` |
| `compress_pdf` | Lossless optimisation plus image downsampling | `{name}_compressed.pdf` |
| `repair_pdf` | Rebuild a damaged PDF with qpdf | `{name}_repaired.pdf` |
| `rotate_pdf` | Rotate all or selected pages by 90, 180 or 270 | `{name}_rotated.pdf` |
| `add_page_numbers` | Stamp page numbers at a chosen position | `{name}_numbered.pdf` |
| `watermark_pdf` | Stamp a text watermark | `{name}_watermarked.pdf` |
| `crop_pdf` | Trim page margins | `{name}_cropped.pdf` |
| `protect_pdf` | Encrypt with a password (AES-256) | `{name}_protected.pdf` |
| `unlock_pdf` | Remove a known password | `{name}_unlocked.pdf` |
| `pdf_to_image` | Render pages to JPG, PNG or WEBP | `{name}.jpg` or `{name}_images.zip` |
| `images_to_pdf` | JPG to PDF: put images into one PDF | `images.pdf` |

### Image tools (11)

| Tool | What it does | Default output |
| --- | --- | --- |
| `resize_image` | Resize to fit or to exact dimensions | `{name}_resized.{ext}` |
| `compress_image` | Re-encode smaller | `{name}_compressed.{ext}` |
| `convert_image` | Convert to JPG, PNG, WEBP, TIFF or BMP | `{name}.{format}` |
| `crop_image` | Cut out a rectangle | `{name}_cropped.{ext}` |
| `rotate_flip_image` | Rotate and/or mirror | `{name}_rotated.{ext}` |
| `upscale_image` | Enlarge 2x, 3x or 4x with sharpening | `{name}_upscaled.{ext}` |
| `remove_background` | Transparent background (GrabCut or colour) | `{name}_cutout.png` |
| `remove_image_watermark` | Inpaint a logo, stamp or watermark region | `{name}_cleaned.{ext}` |
| `auto_enhance_image` | Automatic contrast and tone | `{name}_enhanced.{ext}` |
| `denoise_image` | Reduce grain and noise | `{name}_denoised.{ext}` |
| `compare_images` | Before and after, side by side | `{left name}_compare.{ext}` |

Image inputs can be JPEG, PNG, WEBP, TIFF, BMP, or iPhone HEIC/HEIF photos, which are converted to
JPEG in a temporary copy (your original is not touched).

### Video tools (10)

| Tool | What it does | Default output |
| --- | --- | --- |
| `video_to_gif` | Animated GIF with palette, loop, reverse and boomerang | `{name}.gif` |
| `trim_video` | Keep one part | `{name}_trimmed.mp4` |
| `compress_video` | H.264 at a chosen quality, optional downscale | `{name}_compressed.mp4` |
| `convert_video` | MP4, MOV, MKV, WEBM or AVI | `{name}.{format}` |
| `extract_audio` | Sound track to MP3, WAV, AAC or M4A | `{name}.{format}` |
| `merge_videos` | Join 2 to 20 clips | `merged.mp4` |
| `rotate_video` | Rotate 90, 180 or 270 | `{name}_rotated.mp4` |
| `crop_video` | Cut out a rectangle | `{name}_cropped.mp4` |
| `reverse_video` | Play backwards (clips up to 20 s) | `{name}_reversed.mp4` |
| `change_video_speed` | 0.25x to 4x, sound included | `{name}_speed.mp4` |

### Audio tools (9)

| Tool | What it does | Default output |
| --- | --- | --- |
| `cut_audio` | MP3 cutter: keep one part | `{name}_cut.{ext}` |
| `split_audio` | Equal parts or fixed-length pieces | `{name}_parts.zip` |
| `merge_audio` | Join 2 to 20 tracks | `merged.{format}` |
| `change_audio_volume` | 10% to 400% | `{name}_volume.{ext}` |
| `fade_audio` | Fade in and out | `{name}_faded.{ext}` |
| `change_audio_speed` | 0.25x to 4x, same pitch | `{name}_{factor}x.{ext}` |
| `images_audio_to_video` | Slideshow MP4 from images and a track | `slideshow.mp4` |
| `replace_video_audio` | Swap a video's sound track | `{name}_new_audio.mp4` |
| `add_audio_to_video` | Mix audio into a video's sound | `{name}_with_audio.mp4` |

Audio inputs can be MP3, WAV, M4A, AAC, FLAC, OGG or any video with sound.

### File tools (2)

| Tool | What it does | Default output |
| --- | --- | --- |
| `folder_to_zip` | Zip a folder with its subfolders and hidden files | `{folder}.zip` |
| `files_to_zip` | Zip a list of files | `{name}.zip` or `files.zip` |

Both refuse more than 2 GB of files or more than 20,000 files, before anything is written. See
[ZIP size limit](#zip-size-limit) to change the size.

### Social downloaders (3, use the network)

| Tool | What it does | Default output |
| --- | --- | --- |
| `download_pinterest` | Public Pinterest video or photo pin | `~/Downloads/{title}.mp4` or `.jpg` |
| `download_instagram_reel` | Public Instagram Reel | `~/Downloads/{title}.mp4` |
| `download_instagram_post` | Every photo and video of a public post | `~/Downloads/{caption}.jpg`, `.mp4` or `.zip` |

## Privacy

Every tool except the three social downloaders is **fully offline**: it reads your file, processes
it on your machine and writes the result to your disk. Nothing is sent anywhere.

`download_pinterest`, `download_instagram_reel` and `download_instagram_post` are the **only tools
that use the network**. They fetch public posts with [yt-dlp](https://github.com/yt-dlp/yt-dlp),
accept only the platform's own hosts (so they cannot be pointed at arbitrary URLs), read no cookies
and no login, and carry the MCP `openWorldHint` annotation so clients can tell them apart. Only save
content you own or have permission to keep.

Logs go to stderr only, and file names in them are reduced to a short digest. Error text and
tracebacks, which can contain file paths, are kept out of the log and sent only to the client.
`--log-level DEBUG` adds them back for troubleshooting.

## Folder and size limits

The server runs with your own rights. These limits stop an assistant that was tricked by a document
from reaching the keys and app settings in your home folder's hidden folders, or from filling your
disk with one huge ZIP. The rest of your home folder stays readable unless you set a narrower list.

### Restrict file access (allowlist)

By default the tools can read and write only in:

- your **home folder**, except entries directly in it whose name starts with a dot (`~/.ssh`,
  `~/.config`, `~/.aws` and so on), `~/Library` on macOS and `~/AppData` on Windows. Hidden files
  deeper down, such as `~/project/.git`, are allowed.
- the **system temp folder**: `$TMPDIR` if your client passes it on to the server, otherwise `/tmp`
  (on Windows, `%TEMP%`).

Anything else is refused with an error that says what is allowed. Symlinks are followed first, so
`~/Videos` pointing to another drive is refused too, and so are cloud folders kept in `~/Library`
(iCloud Drive, for example). A path that goes through a hidden entry of your home folder is refused
even when that entry is a symlink to a visible folder, such as `~/.aws` linked to `~/dotfiles/aws`.
The visible folder itself stays allowed, so set a narrower list if you keep keys there. A link into the
temp folder is allowed.

`folder_to_zip` leaves out symlinks to files outside the allowed folders, such as `.venv/bin/python3`
in a Python project, and says so in its result.

To use refused folders, or to limit the server further, set `YOGAN_TOOLZ_MCP_ALLOWED_DIRS` to one or
more folders, separated by `:` on macOS and Linux or `;` on Windows:

```json
{
  "mcpServers": {
    "yogan-toolz": {
      "command": "uvx",
      "args": ["yogan-toolz-mcp"],
      "env": {
        "YOGAN_TOOLZ_MCP_ALLOWED_DIRS": "/Users/me/Documents:/Users/me/Downloads"
      }
    }
  }
}
```

When it is set, it replaces the default: every input and every output must resolve (after following
symlinks) inside one of those folders, or the call is refused with a clear error. Everything in them
is allowed, hidden folders included, so list the folders you work in rather than your whole home
folder. The downloaders save to `~/Downloads` by default, so include it, or pass an allowed
`output_path`.

**To remove the limit**, set it to `/`, or on Windows to your drive roots, such as `C:\;D:\` (written
`C:\\;D:\\` in JSON). The server can then read and write any file your user account can.

### Playlists

The video and audio tools refuse playlists, manifests and scripts (HLS `.m3u8`, DASH `.mpd`, ffconcat
lists, AviSynth `.avs`), whatever the file is called and whichever folders are allowed. They make ffmpeg
read the files they name, which could be anywhere. Pass the video or audio file itself.

### ZIP size limit

`folder_to_zip` and `files_to_zip` take at most 2 GB of files, measured before compression, and at most
20,000 files per ZIP. Set `YOGAN_TOOLZ_MCP_MAX_ZIP_MB` to a whole number of MB to change the size, for
example `"YOGAN_TOOLZ_MCP_MAX_ZIP_MB": "5000"` in the same `env` block. The number of files is fixed.

## Development and testing

```bash
git clone https://github.com/RavanaYogan/yogan-toolz-mcp.git
cd yogan-toolz-mcp
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

The tests call every offline tool end to end through a real MCP client session (the SDK's
in-memory transport) on PDFs, images, audio and video generated during the run. The downloaders are
tested with yt-dlp mocked, and a guard fails any test that opens an internet socket. On Linux you can
also run the suite with networking switched off: `unshare -rn .venv/bin/python -m pytest`.

Try the server interactively with the MCP Inspector:

```bash
npx @modelcontextprotocol/inspector uv run yogan-toolz-mcp
```

### Where the tools come from

`src/yogan_toolz_mcp/core/` is a copy of the YOGAN-Toolz backend processors and the services they
use, with only the `app.` imports rewritten. Two small shims (`core/config.py` and
`core/services/workspace_service.py`) stand in for the web-only modules they read. To pull in
upstream changes:

```bash
git clone https://github.com/RavanaYogan/yogan-toolz.git /tmp/yogan-toolz
uv run python scripts/sync_core.py /tmp/yogan-toolz
git diff src/yogan_toolz_mcp/core
```

## Where to find it

- **PyPI:** [pypi.org/project/yogan-toolz-mcp](https://pypi.org/project/yogan-toolz-mcp/)
- **Official MCP Registry:** `io.github.RavanaYogan/yogan-toolz-mcp`
  ([registry.modelcontextprotocol.io](https://registry.modelcontextprotocol.io/v0/servers?search=yogan-toolz-mcp))
- **Web version:** [yogan-toolz.vercel.app](https://yogan-toolz.vercel.app), the same tools in the browser
- **Project page:** [ravanayogan.github.io/projects](https://ravanayogan.github.io/projects/#yogan-toolz-mcp)

## FAQ

**Does it upload my files?** No. All tools except the three social downloaders work offline, on
your computer.

**Do I need ffmpeg, qpdf or ImageMagick installed?** No. ffmpeg comes with imageio-ffmpeg, qpdf with
pikepdf and PDFium with pypdfium2.

**Why must paths be absolute?** The server's working directory is whatever your MCP client chose, so
a relative path would be ambiguous. `~/file.pdf` works.

**Will it overwrite my files?** Never. Results get a new name, and a taken name gets ` (1)`, ` (2)`
and so on. Inputs are only read.

**Does it do OCR or AI upscaling?** Not in this version. Upscaling is classic Lanczos resampling with
sharpening.

**Can it unlock a PDF without the password?** No. `unlock_pdf` removes a password you already know.

**Which Python versions?** Python 3.12 and newer.

## Support the project

If yogan-toolz-mcp saves you a trip to an online converter, please
[star it on GitHub](https://github.com/RavanaYogan/yogan-toolz-mcp) so other people can find it, and
[follow @RavanaYogan](https://github.com/RavanaYogan) for new tools. Bug reports and tool ideas are
welcome in [Issues](https://github.com/RavanaYogan/yogan-toolz-mcp/issues).

## Author and license

Built by [Malan Amirtha Yogan](https://ravanayogan.github.io/).

Based on [YOGAN-Toolz](https://github.com/RavanaYogan/yogan-toolz) by
[Ravana Yogan](https://github.com/RavanaYogan), MIT License. Try the web version at
[yogan-toolz.vercel.app](https://yogan-toolz.vercel.app).

Released under the [MIT License](https://github.com/RavanaYogan/yogan-toolz-mcp/blob/main/LICENSE).
Third-party components keep their own licenses. The video and audio tools run the static ffmpeg
binary shipped by `imageio-ffmpeg` (a GPL-3.0 build) as a separate program; it is not linked into
this code.

## More from Ravana Yogan

- [YOGAN-Toolz](https://github.com/RavanaYogan/yogan-toolz) - the web app these tools come from, live at
  [yogan-toolz.vercel.app](https://yogan-toolz.vercel.app)
- [Notch Island for Linux](https://github.com/RavanaYogan/notch-island) - Dynamic Island-style notch for GNOME
- [Notch Island for Windows](https://github.com/RavanaYogan/notch-island-windows) - the same notch for Windows 10 and 11
- [AI Email Assistant](https://github.com/RavanaYogan/email-assistant-summarizer) - CrewAI agents that triage Gmail and draft replies
- [Kumbha](https://github.com/RavanaYogan/kumbha) - offline voice assistant for Windows
- [Nyabagam](https://github.com/RavanaYogan/nyabagam) - local-first diary that answers questions about your past
- Portfolio: [ravanayogan.github.io](https://ravanayogan.github.io/)
