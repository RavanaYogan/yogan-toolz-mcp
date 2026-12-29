# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-29

### Changed
- **Behaviour change: the tools no longer reach every file by default.** When
  `YOGAN_TOOLZ_MCP_ALLOWED_DIRS` is unset or empty, they can read and write only in your home folder
  and the system temp folder. Entries directly in the home folder that start with a dot (such as
  `~/.ssh` and `~/.config`), `~/Library` on macOS and `~/AppData` on Windows are refused, also when they
  are symlinks to a visible folder. Other drives and symlinks to them are refused too.
  To undo it, set `YOGAN_TOOLZ_MCP_ALLOWED_DIRS` to `/` (on Windows, to the drive roots, such as
  `C:\;D:\`), or list just the folders you need. Setups that already set it work as before, except for
  the next three entries.
- **Behaviour change: the video and audio tools always refuse playlists, manifests and scripts** (HLS,
  DASH, ffconcat and AviSynth), because ffmpeg then reads the files they name, which could be anywhere.
- **Behaviour change: `folder_to_zip` leaves out symlinks to files outside the allowed folders**, such as
  `.venv/bin/python3` in a Python project, and says so in its result. With
  `YOGAN_TOOLZ_MCP_ALLOWED_DIRS` set, it used to refuse the whole folder.
- **Behaviour change: `folder_to_zip` and `files_to_zip` refuse more than 2 GB of files or more than
  20,000 files**, before anything is written. To change the size limit, set
  `YOGAN_TOOLZ_MCP_MAX_ZIP_MB` to a whole number of MB. The number of files is fixed.
- **Behaviour change: `pdf_to_image` refuses pages over 80 megapixels**, and runs over 2,000 megapixels,
  before anything is rendered. Such pages could use up the computer's memory.
- `merge_videos` joins clips of the same format without re-encoding them, so no quality is lost. Clips that
  differ are fitted to the largest clip instead of the first one.
- The downloaders stop at 1 GB (it was 8 GB) and after 5 minutes, and no longer follow a redirect away from
  the platform's own servers.

### Fixed
- A file whose name ffmpeg takes as a pattern, such as `frame%d.png`, is now read itself. Before, ffmpeg
  read `frame1.png`, `frame2.png` and so on instead, even when those were symlinks to refused files.

## [0.1.4] - 2026-12-11

### Fixed
- `remove_background` segments photos over 2 MP on a scaled-down copy and scales the mask back up:
  a 24 MP photo drops from 37 s and 4.9 GB to 9.5 s and 0.62 GB, with the same cutout (99.75% IoU).
- A truncated or damaged image now returns a clean tool error ("Image is damaged or incomplete
  and could not be read.") instead of an unexpected `OSError`.

## [0.1.3] - 2026-12-11

### Fixed
- File paths no longer reach the stderr log: the MCP SDK's tool-failure line keeps only the tool
  name, and tracebacks are replaced by the exception class. `--log-level DEBUG` keeps full detail.
  The client still receives the full error.

### Changed
- `crop_pdf`, `resize_image` and `rotate_flip_image` descriptions say which option must be set.

## [0.1.2] - 2026-12-11

### Changed
- README: a "What you can ask" section with example prompts and a "Where to find it" section
  linking PyPI, the MCP Registry, the web version and the project page.
- More PyPI keywords for PDF, image, video and audio tasks.

## [0.1.1] - 2026-12-10

### Fixed
- MCP registry name is now `io.github.RavanaYogan/yogan-toolz-mcp`, matching the GitHub owner's
  exact case, which the registry requires for GitHub sign-in.

### Added
- `registry.yml` workflow: publishes `server.json` to the official MCP registry after each PyPI
  release, signed in with GitHub OIDC.

## [0.1.0] - 2026-12-10

### Added

- MCP server over stdio, `yogan-toolz-mcp`, built on the official MCP Python SDK.
- 50 tools from YOGAN-Toolz: 15 PDF, 11 image, 10 video, 9 audio, 2 file (ZIP) and 3 social
  downloaders (Pinterest, Instagram Reels, Instagram posts).
- Local file paths as input, with the same input checks as the YOGAN-Toolz uploads, including
  HEIC/HEIF conversion and damaged PDFs for repair.
- Results written next to the input by default, never overwriting an existing file, and returned
  as structured output (`output_path`, `page_count`, `file_count`, `details`).
- Optional folder allowlist through `YOGAN_TOOLZ_MCP_ALLOWED_DIRS`.
- `openWorldHint` on the three downloaders, the only tools that use the network.
- `scripts/sync_core.py` to re-copy the YOGAN-Toolz processors and services.

[0.2.0]: https://github.com/RavanaYogan/yogan-toolz-mcp/releases/tag/v0.2.0
[0.1.4]: https://github.com/RavanaYogan/yogan-toolz-mcp/releases/tag/v0.1.4
[0.1.3]: https://github.com/RavanaYogan/yogan-toolz-mcp/releases/tag/v0.1.3
[0.1.2]: https://github.com/RavanaYogan/yogan-toolz-mcp/releases/tag/v0.1.2
[0.1.1]: https://github.com/RavanaYogan/yogan-toolz-mcp/releases/tag/v0.1.1
[0.1.0]: https://github.com/RavanaYogan/yogan-toolz-mcp/releases/tag/v0.1.0
