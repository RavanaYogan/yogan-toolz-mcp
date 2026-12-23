"""The default folder limit: home without its private entries, plus the temp folder."""

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg
import pytest
from helpers import error_text, output_of, video_size, zip_names

from yogan_toolz_mcp.inputs import require_audio, require_image, require_video
from yogan_toolz_mcp.paths import (
    ALLOWED_DIRS_ENV,
    MAX_LINKS_FOLLOWED,
    InputError,
    check_allowed,
    resolve_input_path,
)
from yogan_toolz_mcp.runner import call_scope

HLS_PLAYLIST = "#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\n{media}\n#EXT-X-ENDLIST\n"
DASH_MANIFEST = (
    '<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT2S" '
    'profiles="urn:mpeg:dash:profile:isoff-on-demand:2011"><Period><AdaptationSet mimeType="video/mp4">'
    '<Representation id="1" bandwidth="1000"><BaseURL>{media}</BaseURL></Representation>'
    "</AdaptationSet></Period></MPD>"
)
CONCAT_LIST = "ffconcat version 1.0\nfile linked.mp4\n"
# An ID3 tag of 30 blanks, as music files have. Older ffmpeg versions look for a playlist behind it.
AUDIO_TAG = "ID3\x03\x00\x00\x00\x00\x00\x1e" + " " * 30


@dataclass(frozen=True)
class Folders:
    """The stand-in home and temp folders of a test, side by side under root."""

    root: Path
    home: Path
    temp: Path


def _set_home(monkeypatch: pytest.MonkeyPatch, home: str) -> None:
    """Point the current user's home folder at home."""
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("USERPROFILE", home)


def _refusal(path: Path) -> str:
    """The message check_allowed refuses path with."""
    with pytest.raises(InputError) as refusal:
        check_allowed(path)
    return str(refusal.value)


def _ffmpeg_opens(path: Path) -> bool:
    """True when the bundled ffmpeg can play path."""
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-i", str(path), "-f", "null", "-"]
    return subprocess.run(command, capture_output=True, timeout=30).returncode == 0


@pytest.fixture
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Folders:
    """A home and a temp folder of this test's own, so nothing else is allowed by default."""
    root = tmp_path.resolve()
    created = Folders(root=root, home=root / "home", temp=root / "temp")
    created.home.mkdir()
    created.temp.mkdir()
    _set_home(monkeypatch, str(created.home))
    monkeypatch.setattr(tempfile, "tempdir", str(created.temp))
    return created


@pytest.fixture
def linked_dotfiles(folders: Folders) -> Folders:
    """A home whose private entries are symlinks into the visible ~/dotfiles, as dotfile tools make them."""
    dotfiles = folders.home / "dotfiles"
    (dotfiles / "aws").mkdir(parents=True)
    (dotfiles / "aws" / "credentials").write_text("secret")
    (dotfiles / "netrc").write_text("secret")
    (folders.home / ".aws").symlink_to("dotfiles/aws")
    (folders.home / ".netrc").symlink_to(dotfiles / "netrc")
    (folders.home / ".config").mkdir()
    (folders.home / ".config" / "token").symlink_to(dotfiles / "netrc")
    (folders.home / "project").mkdir()
    (folders.home / "project" / "notes.txt").symlink_to("../.aws/credentials")
    return folders


@pytest.mark.parametrize(
    "relative_path",
    [
        "home",
        "home/report.pdf",
        "home/project/.env",
        "home/project/.git/config",
        "temp/report.pdf",
        "temp/.hidden/report.pdf",
    ],
)
def test_default_allows_home_and_temp(folders, relative_path):
    check_allowed(folders.root / relative_path)


@pytest.mark.parametrize(
    "relative_path",
    [
        "",
        "elsewhere/report.pdf",
        "home-backup/report.pdf",
        "home/.bashrc",
        "home/.ssh",
        "home/.ssh/id_rsa",
        "home/.config/app/settings.json",
    ],
)
def test_default_refuses_everything_else(folders, relative_path):
    message = _refusal(folders.root / relative_path)
    assert str(folders.home) in message
    assert str(folders.temp) in message
    assert "starting with a dot" in message
    assert ALLOWED_DIRS_ENV in message


@pytest.mark.parametrize("setting", ["", "  ", os.pathsep])
def test_empty_setting_keeps_the_default_limit(folders, monkeypatch, setting):
    monkeypatch.setenv(ALLOWED_DIRS_ENV, setting)
    check_allowed(folders.home / "report.pdf")
    _refusal(folders.home / ".ssh" / "id_rsa")


@pytest.mark.parametrize(
    ("platform", "folder_name", "is_refused"),
    [
        ("darwin", "Library", True),
        ("darwin", "library", True),
        ("darwin", "AppData", False),
        ("win32", "AppData", True),
        ("win32", "appdata", True),
        ("win32", "Library", False),
        ("linux", "Library", False),
        ("linux", "AppData", False),
    ],
)
def test_app_data_folder_is_private(folders, monkeypatch, platform, folder_name, is_refused):
    monkeypatch.setattr(sys, "platform", platform)
    app_data_file = folders.home / folder_name / "Cookies"
    if is_refused:
        assert folder_name.casefold() in _refusal(folders.root / "elsewhere").casefold()
        _refusal(app_data_file)
    else:
        check_allowed(app_data_file)
    check_allowed(folders.home / "project" / folder_name / "notes.txt")


def test_private_folder_is_refused_through_dots_and_symlinks(folders):
    private_key = folders.home / ".ssh" / "id_rsa"
    private_key.parent.mkdir()
    private_key.write_text("key")
    (folders.home / "notes.txt").symlink_to(private_key)
    (folders.temp / "notes.txt").symlink_to(private_key)
    for disguised_path in ("home/../home/.ssh/id_rsa", "home/notes.txt", "temp/notes.txt"):
        with pytest.raises(InputError, match="is refused"):
            resolve_input_path(str(folders.root / disguised_path))


@pytest.mark.parametrize(
    "requested_path",
    [
        "~/.aws",
        "~/.aws/credentials",
        "~/.netrc",
        "~/.config/token",
        "~/project/../.aws/credentials",
        "~/project/notes.txt",
    ],
)
@pytest.mark.parametrize("home_is_linked", [False, True])
def test_private_entry_linked_to_a_visible_folder_is_refused(
    linked_dotfiles, monkeypatch, requested_path, home_is_linked
):
    if home_is_linked:
        linked_home = linked_dotfiles.root / "linked-home"
        linked_home.symlink_to(linked_dotfiles.home)
        _set_home(monkeypatch, str(linked_home))
    with pytest.raises(InputError, match=r"home/\.\S+ is refused: by default only the home folder"):
        resolve_input_path(requested_path)


@pytest.mark.parametrize("requested_path", [".aws/credentials", ".netrc", "slashes.txt"])
def test_private_link_is_refused_however_home_is_written(linked_dotfiles, requested_path):
    (linked_dotfiles.home / "slashes.txt").symlink_to(f"/{linked_dotfiles.home}/.aws/credentials")
    with pytest.raises(InputError, match="is refused: by default only the home folder"):
        resolve_input_path(f"/{linked_dotfiles.home}/{requested_path}")


def test_a_second_mount_of_home_does_not_open_private_links(linked_dotfiles, monkeypatch):
    # Mounting needs root, so the folder comparison answers as it does for a second mount of home.
    second_mount = linked_dotfiles.root / "mounted-home"
    second_mount.mkdir()
    (second_mount / ".aws").symlink_to(linked_dotfiles.home / "dotfiles" / "aws")
    same_file = Path.samefile
    monkeypatch.setattr(Path, "samefile", lambda path, other: path == second_mount or same_file(path, other))
    with pytest.raises(InputError, match=r"mounted-home/\.aws is refused"):
        resolve_input_path(str(second_mount / ".aws" / "credentials"))


def test_home_under_another_name_keeps_its_rules(folders, monkeypatch):
    # Mounting needs root, so the folder comparison answers as it does for a second mount of home.
    second_mount = folders.temp / "mounted-home"
    (second_mount / ".ssh").mkdir(parents=True)
    same_file = Path.samefile
    monkeypatch.setattr(Path, "samefile", lambda path, other: path == second_mount or same_file(path, other))
    check_allowed(second_mount / "report.pdf")
    with pytest.raises(InputError, match="is refused"):
        check_allowed(second_mount / ".ssh" / "id_rsa")


def test_missing_home_folder_leaves_only_temp(folders, monkeypatch):
    _set_home(monkeypatch, str(folders.root / "no-such-home"))
    check_allowed(folders.temp / "report.pdf")
    assert "no usable home folder" in _refusal(folders.root / "no-such-home" / "report.pdf")


def test_visible_target_of_a_private_link_stays_allowed(linked_dotfiles):
    credentials = linked_dotfiles.home / "dotfiles" / "aws" / "credentials"
    assert resolve_input_path("~/dotfiles/aws/credentials") == credentials


def test_setting_ignores_private_links(linked_dotfiles, monkeypatch):
    monkeypatch.setenv(ALLOWED_DIRS_ENV, str(linked_dotfiles.home))
    credentials = linked_dotfiles.home / "dotfiles" / "aws" / "credentials"
    assert resolve_input_path("~/.aws/credentials") == credentials


def test_temp_folder_behind_a_private_link_is_allowed(folders, monkeypatch):
    (folders.home / ".temp").symlink_to(folders.temp)
    monkeypatch.setattr(tempfile, "tempdir", str(folders.home / ".temp"))
    (folders.temp / "report.pdf").write_text("report")
    assert resolve_input_path("~/.temp/report.pdf") == folders.temp / "report.pdf"


@pytest.mark.parametrize("link_count", [MAX_LINKS_FOLLOWED, MAX_LINKS_FOLLOWED + 1])
def test_long_symlink_chains_are_refused(folders, link_count):
    report = folders.home / "report.pdf"
    report.write_text("report")
    target = report
    for link_number in range(link_count):
        link = folders.home / f"link-{link_number}"
        link.symlink_to(target)
        target = link
    if link_count > MAX_LINKS_FOLLOWED:
        with pytest.raises(InputError, match="too many symlinks"):
            resolve_input_path(str(target))
    else:
        assert resolve_input_path(str(target)) == report


def test_symlinked_home_folder(folders, monkeypatch):
    linked_home = folders.root / "linked-home"
    linked_home.symlink_to(folders.home)
    _set_home(monkeypatch, str(linked_home))
    report = folders.home / "report.pdf"
    report.write_text("report")
    assert resolve_input_path("~/report.pdf") == report
    assert resolve_input_path(str(report)) == report
    with pytest.raises(InputError, match="is refused"):
        resolve_input_path("~/.ssh/id_rsa")


def test_symlinked_temp_folder(folders, monkeypatch):
    linked_temp = folders.root / "linked-temp"
    linked_temp.symlink_to(folders.temp)
    monkeypatch.setattr(tempfile, "tempdir", str(linked_temp))
    check_allowed(folders.temp / "report.pdf")


def test_temp_folder_inside_a_private_home_folder(folders, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(folders.home / ".cache" / "temp"))
    check_allowed(folders.home / ".cache" / "temp" / "report.pdf")
    _refusal(folders.home / ".cache" / "browser" / "history.db")


@pytest.mark.parametrize("temp_relative_path", ["", "home"])
def test_temp_folder_does_not_open_private_home_folders(folders, monkeypatch, temp_relative_path):
    monkeypatch.setattr(tempfile, "tempdir", str(folders.root / temp_relative_path))
    check_allowed(folders.home / "report.pdf")
    _refusal(folders.home / ".ssh" / "id_rsa")


def test_temp_folder_at_the_filesystem_root_allows_nothing(folders, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", folders.root.anchor)
    check_allowed(folders.home / "report.pdf")
    _refusal(folders.root / "elsewhere" / "report.pdf")


@pytest.mark.parametrize("home_setting", ["/", "", "relative/home"])
def test_unusable_home_folder_leaves_only_temp(folders, monkeypatch, home_setting):
    _set_home(monkeypatch, home_setting)
    check_allowed(folders.temp / "report.pdf")
    message = _refusal(folders.home / "report.pdf")
    assert f"only the temp folder ({folders.temp}) is allowed" in message
    assert ALLOWED_DIRS_ENV in message


def test_unknown_home_folder_leaves_only_temp(folders, monkeypatch):
    def unknown_home() -> Path:
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "home", unknown_home)
    check_allowed(folders.temp / "report.pdf")
    assert "no usable home folder" in _refusal(folders.home / "report.pdf")


def test_filesystem_root_setting_removes_the_limit(folders, monkeypatch):
    monkeypatch.setenv(ALLOWED_DIRS_ENV, folders.root.anchor)
    check_allowed(folders.root / "elsewhere" / "report.pdf")
    check_allowed(folders.home / ".ssh" / "id_rsa")


def test_setting_replaces_the_default_folders(folders, monkeypatch):
    monkeypatch.setenv(ALLOWED_DIRS_ENV, str(folders.home / ".config"))
    check_allowed(folders.home / ".config" / "settings.json")
    for path in (folders.home / "report.pdf", folders.temp / "report.pdf"):
        assert "outside the directories allowed" in _refusal(path)


@pytest.mark.anyio
async def test_tools_refuse_a_path_outside_the_default_folders(call_tool, workspace, folders):
    source = workspace("pdf")
    message = error_text(await call_tool("compress_pdf", {"input_path": str(source)}))
    assert "by default only the home folder" in message


@pytest.mark.anyio
async def test_tools_accept_the_temp_folder(call_tool, workspace, folders, monkeypatch):
    source = workspace("pdf")
    monkeypatch.setattr(tempfile, "tempdir", str(source.parent))
    written = output_of(await call_tool("compress_pdf", {"input_path": str(source)}))
    assert written.parent == source.parent


@pytest.mark.anyio
async def test_tools_refuse_to_write_into_a_private_home_folder(call_tool, sample_files, folders):
    source = Path(shutil.copy(sample_files["pdf"], folders.home))
    private_folder = folders.home / ".config"
    private_folder.mkdir()
    arguments = {"input_path": str(source), "output_path": str(private_folder)}
    message = error_text(await call_tool("compress_pdf", arguments))
    assert "is refused" in message
    assert list(private_folder.iterdir()) == []


@pytest.mark.anyio
async def test_zipping_the_whole_home_folder_is_refused(call_tool, folders):
    (folders.home / "notes.txt").write_text("notes")
    (folders.home / ".ssh").mkdir()
    (folders.home / ".ssh" / "id_rsa").write_text("key")
    arguments = {"folder_path": str(folders.home), "output_path": str(folders.temp)}
    message = error_text(await call_tool("folder_to_zip", arguments))
    assert "id_rsa is refused" in message
    assert list(folders.temp.iterdir()) == []


@pytest.mark.anyio
async def test_zipping_a_project_keeps_its_hidden_files(call_tool, folders):
    project = folders.home / "project"
    (project / ".git").mkdir(parents=True)
    (project / ".git" / "config").write_text("[core]")
    (project / ".env").write_text("MODE=test")
    written = output_of(await call_tool("folder_to_zip", {"folder_path": str(project)}))
    assert zip_names(written) == ["project/.env", "project/.git/config"]


@pytest.mark.anyio
@pytest.mark.parametrize("is_listed", [False, True], ids=["default", "allowlist"])
async def test_zipping_leaves_out_symlinks_to_files_outside(call_tool, folders, monkeypatch, is_listed):
    project = folders.home / "project"
    (project / ".venv" / "bin").mkdir(parents=True)
    (project / "main.py").write_text("print()")
    (project / "copy.py").symlink_to("main.py")
    system_python = folders.root / "python3"
    system_python.write_text("binary")
    (project / ".venv" / "bin" / "python3").symlink_to(system_python)
    private_key = folders.home / ".ssh" / "id_rsa"
    private_key.parent.mkdir()
    private_key.write_text("key")
    (project / "notes.txt").symlink_to(private_key)
    if is_listed:
        monkeypatch.setenv(ALLOWED_DIRS_ENV, str(project) + os.pathsep + str(folders.temp))
    arguments = {"folder_path": str(project), "output_path": str(folders.temp)}
    result = await call_tool("folder_to_zip", arguments)
    assert zip_names(output_of(result)) == ["project/copy.py", "project/main.py"]
    assert result.structured_content["details"]["Left out"] == (
        "2 symlink(s) to files outside the allowed folders, such as project/.venv/bin/python3"
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("files_to_zip", {"input_paths": ["~/.aws/credentials"], "output_path": "~/copy.zip"}),
        ("folder_to_zip", {"folder_path": "~/.aws", "output_path": "~/copy.zip"}),
        ("folder_to_zip", {"folder_path": "~/project", "output_path": "~/copy.zip"}),
        ("files_to_zip", {"input_paths": ["~/dotfiles/netrc"], "output_path": "~/.aws/copy.zip"}),
        ("files_to_zip", {"input_paths": ["~/dotfiles/netrc"], "output_path": "~/.aws"}),
    ],
)
async def test_zip_tools_refuse_private_links(call_tool, linked_dotfiles, tool_name, arguments):
    message = error_text(await call_tool(tool_name, arguments))
    assert f"{linked_dotfiles.home / '.aws'} is refused" in message
    assert list(linked_dotfiles.home.rglob("*.zip")) == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool_name", "private_sample", "file_name", "playlist"),
    [
        ("change_audio_speed", "mp3", "song.m3u8", HLS_PLAYLIST),
        ("compress_video", "video", "clip.mpd", DASH_MANIFEST),
        ("compress_video", "video", "clip.mp4", DASH_MANIFEST),
        ("compress_video", "video", "marked.mp4", "\ufeff" + DASH_MANIFEST),
        ("compress_video", "video", "padded.mp4", " " * 9000 + DASH_MANIFEST),
        ("compress_video", "video", "comment.mp4", "<!--G-->" + DASH_MANIFEST),
        ("compress_video", "video", "small.mp4", DASH_MANIFEST.replace("MPD", "mpd")),
        ("compress_video", "video", "list.mp4", CONCAT_LIST),
    ],
    ids=[
        "hls",
        "dash",
        "dash-as-mp4",
        "dash-after-mark",
        "dash-after-blanks",
        "dash-after-comment",
        "dash-in-small-letters",
        "ffconcat",
    ],
)
async def test_playlists_cannot_reach_a_private_file(
    call_tool, sample_files, folders, monkeypatch, tool_name, private_sample, file_name, playlist
):
    private_folder = folders.home / ".private"
    private_folder.mkdir()
    private_file = Path(shutil.copy(sample_files[private_sample], private_folder))
    downloads = folders.home / "Downloads"
    downloads.mkdir()
    (downloads / "linked.mp4").symlink_to(private_file)
    source = downloads / file_name
    source.write_text(playlist.format(media=private_file), encoding="utf-8")
    arguments = {"input_path": str(source), "output_path": str(folders.home)}
    if tool_name == "change_audio_speed":
        arguments |= {"factor": 2, "format": "mp3"}
    assert _ffmpeg_opens(source), "This playlist does not work, so refusing it would prove nothing."

    for setting in ("", str(downloads) + os.pathsep + str(folders.home), "/"):
        monkeypatch.setenv(ALLOWED_DIRS_ENV, setting)
        message = error_text(await call_tool(tool_name, arguments))
        assert f"{file_name}: Playlists, manifests and scripts are refused" in message
        assert [path for path in folders.home.iterdir() if path.is_file()] == []


@pytest.mark.parametrize(
    "playlist", [HLS_PLAYLIST, DASH_MANIFEST, CONCAT_LIST], ids=["hls", "dash", "ffconcat"]
)
def test_playlists_behind_an_audio_tag_are_refused(folders, playlist):
    source = folders.home / "song.mp3"
    source.write_text(AUDIO_TAG + playlist, encoding="latin-1")
    for require_input in (require_audio, require_video):
        with pytest.raises(InputError, match="Playlists, manifests and scripts are refused"):
            require_input(str(source))


def test_a_song_whose_comment_names_a_playlist_is_accepted(sample_files, folders):
    song = folders.home / "song.mp3"
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-i", str(sample_files["mp3"])]
    subprocess.run([*command, "-metadata", "comment=#EXTM3U ffconcat version 1.0", str(song)], check=True)
    assert require_audio(str(song)).path == song


@pytest.mark.anyio
@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder that stays closed")
async def test_zipping_leaves_out_a_symlink_into_a_closed_folder(call_tool, folders):
    closed = folders.root / "closed"
    closed.mkdir()
    (closed / "secret.txt").write_text("secret")
    project = folders.home / "project"
    project.mkdir()
    (project / "main.py").write_text("print()")
    (project / "link.txt").symlink_to(closed / "secret.txt")
    closed.chmod(0)
    try:
        result = await call_tool("folder_to_zip", {"folder_path": str(project)})
    finally:
        closed.chmod(0o700)
    assert zip_names(output_of(result)) == ["project/main.py"]
    assert "project/link.txt" in result.structured_content["details"]["Left out"]


def test_a_camcorder_clip_that_starts_like_a_manifest_is_accepted(sample_files, folders):
    clip = folders.home / "clip.mts"
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-i", str(sample_files["video"])]
    subprocess.run([*command, "-c:a", "ac3", "-mpegts_m2ts_mode", "1", str(clip)], check=True)
    # Every packet of an .mts file starts with a clock, so its first byte can be any character.
    with clip.open("r+b") as clip_file:
        clip_file.write(b"<")
    assert require_video(str(clip)).path == clip
    assert require_audio(str(clip)).path == clip


def test_avisynth_scripts_are_refused(folders):
    script = folders.home / "clip.AVS"
    script.write_text('AviSource("private.avi")')
    with pytest.raises(InputError, match="scripts are refused"):
        require_video(str(script))


@pytest.mark.anyio
async def test_name_pattern_cannot_reach_a_private_file(call_tool, sample_files, folders):
    private_picture = Path(shutil.copy(sample_files["jpeg"], folders.home / ".private.jpg"))
    (folders.home / "frame1.jpg").symlink_to(private_picture)
    source = Path(shutil.copy(sample_files["jpeg_second"], folders.home / "frame%d.jpg"))
    written = output_of(await call_tool("compress_video", {"input_path": str(source)}))
    assert written.name == "frame%d_compressed.mp4"
    assert video_size(written) == (200, 300)


@pytest.mark.parametrize("require_input", [require_image, require_video])
@pytest.mark.parametrize(
    "file_name", ["frame%d.jpg", "frame%03d.jpg", "%*.jpg", "%[a-z].jpg", "50% off.jpg", "a%%.jpg"]
)
@pytest.mark.parametrize("can_link", [True, False])
def test_ffmpeg_gets_a_plain_name_for_a_name_pattern(
    sample_files, folders, monkeypatch, require_input, file_name, can_link
):
    def refuse_link(_link: Path, _target: Path) -> None:
        raise OSError("symlinks need a privilege here")

    if not can_link:
        monkeypatch.setattr(Path, "symlink_to", refuse_link)
    source = Path(shutil.copy(sample_files["jpeg"], folders.home / file_name))
    with call_scope() as scratch_folder:
        checked = require_input(str(source))
        assert checked.original_path == source
        assert checked.path.is_relative_to(scratch_folder)
        assert "%" not in checked.path.name
        assert checked.path.read_bytes() == source.read_bytes()


def test_ffmpeg_gets_the_file_itself_for_other_names(sample_files, folders):
    source = Path(shutil.copy(sample_files["video"], folders.home / "half [off] {1}.mp4"))
    assert require_video(str(source)).path == source


@pytest.mark.anyio
async def test_audio_parts_keep_a_name_with_a_percent_sign(call_tool, sample_files, folders):
    source = Path(shutil.copy(sample_files["mp3"], folders.home / "100%dance.mp3"))
    written = output_of(await call_tool("split_audio", {"input_path": str(source), "parts": 2}))
    assert zip_names(written) == ["100%dance_part01.mp3", "100%dance_part02.mp3"]
