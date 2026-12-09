"""Files that a Linux file manager copied (`platform/linux.py`): the one
local file in GNOME's list or in the standard list of URIs."""

import pytest

from pixeldeck.platform import linux

pytestmark = pytest.mark.commit

GNOME, URIS = linux.COPIED_FILES


def test_the_one_local_file_in_a_list_of_copied_files_is_found():
    assert linux.copied_file(GNOME, b"copy\nfile:///home/user/Desktop/dance.gif") == "/home/user/Desktop/dance.gif"
    assert linux.copied_file(GNOME, b"cut\nfile:///home/user/a%20b.png\n") == "/home/user/a b.png"
    assert linux.copied_file(URIS, b"# from Dolphin\r\nfile://localhost/tmp/x.gif\r\n") == "/tmp/x.gif"
    assert linux.copied_file(GNOME, b"copy\nfile:///a.png\nfile:///b.png") is None     # several files
    assert linux.copied_file(URIS, b"https://example.com/x.gif") is None                # not a file
    assert linux.copied_file(URIS, b"file://server/share/x.gif") is None                # not local
    assert linux.copied_file(GNOME, b"copy\n") is None and linux.copied_file(URIS, b"") is None
