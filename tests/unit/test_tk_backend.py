"""The tkinter backend with its window hidden (PLAN.md, 4.7): every screen pixel an
exact copy of its canvas pixel, black bars, coordinates mapped back."""

import random
import sys

import pytest

pytestmark = pytest.mark.commit

tk_backend = pytest.importorskip("pixeldeck.platform.tk_backend")

from pixeldeck.pixels.events import Leave, MouseDown, MouseMove, MouseUp  # noqa: E402


@pytest.fixture(scope="module")
def platform():
    try:
        p = tk_backend.TkPlatform(fullscreen=False, hidden=True)
    except Exception as e:          # no display
        pytest.skip(f"no display: {e}")
    yield p
    p.root.destroy()


def frame(seed=1):
    rng = random.Random(seed)
    return bytes(rng.randrange(256) for _ in range(320 * 180 * 3))


@pytest.mark.parametrize("size,k,bars", [((960, 540), 3, (0, 0)), ((1366, 768), 4, (43, 24)),
                                         ((700, 400), 2, (30, 20))])
def test_every_screen_pixel_copies_its_canvas_pixel(platform, size, k, bars):
    platform.resize(size)
    rgb = frame(k)
    platform.show(rgb)
    rng = random.Random(9)
    for _ in range(40):
        x, y = rng.randrange(320), rng.randrange(180)
        want = tuple(rgb[3 * (y * 320 + x):3 * (y * 320 + x) + 3])
        for dx in (0, k - 1):
            for dy in (0, k - 1):
                got = platform.big.get(bars[0] + x * k + dx, bars[1] + y * k + dy)
                assert tuple(got) == want
    if bars[0]:
        assert tuple(platform.big.get(bars[0] - 1, bars[1])) == (0, 0, 0)


def test_only_the_changed_area_is_copied_again(platform):
    platform.resize((960, 540))
    a = bytearray(frame(3))
    platform.show(bytes(a))
    a[3 * (100 * 320 + 200):3 * (100 * 320 + 200) + 3] = b"\x01\x02\x03"
    assert tk_backend.changed_box(platform.last, bytes(a)) == (200, 100, 201, 101)
    platform.show(bytes(a))
    assert tuple(platform.big.get(600, 300)) == (1, 2, 3)


def test_on_windows_the_1_ms_timer_is_held_only_while_something_animates_quickly(platform, monkeypatch):
    """Windows rounds timers up to about 15.6 ms: a transition's 16 ms frames
    and a GIF's 20 ms look need its 1 ms timer, asked for once and given
    back once nothing animates that fast. Linux is never asked."""
    asked = []
    monkeypatch.setattr(tk_backend.windows, "fine_timer", lambda on: asked.append(on) or True)
    monkeypatch.setattr(platform, "fine", False)
    monkeypatch.setattr(tk_backend, "WINDOWS", False)
    platform.time_finely(True)
    assert asked == [] and not platform.fine
    monkeypatch.setattr(tk_backend, "WINDOWS", True)
    for on in (True, True, False, False, True):
        platform.time_finely(on)
    assert asked == [True, False, True]
    platform.time_finely(False)
    assert asked[-1] is False and not platform.fine
    from pixeldeck.app.app import TRANSITION_FRAME_MS
    from pixeldeck.doc.objects.gif import LOOK_MS
    assert tk_backend.FINE_BELOW_MS > max(TRANSITION_FRAME_MS, LOOK_MS)


def test_keys_are_named_by_the_character_they_type():
    assert tk_backend.key_from("question", "?", 1).key == "?"
    assert tk_backend.key_from("s", "\x13", 4) == tk_backend.Key("s", frozenset({"ctrl"}))
    assert tk_backend.key_from("Prior", "", 0).key == "PgUp"
    assert tk_backend.key_from("Alt_L", "", 0).key == "Alt"
    assert tk_backend.key_from("F5", "", 1) == tk_backend.Key("F5", frozenset({"shift"}))


def test_mouse_events_carry_shift_and_ctrl():
    assert tk_backend.mouse_mods(0) == frozenset()
    assert tk_backend.mouse_mods(0x1 | 0x10) == {"shift"}
    assert tk_backend.mouse_mods(0x4 | 0x1) == {"shift", "ctrl"}


def test_with_ctrl_the_zoom_keys_are_named_by_their_keys_the_keypads_too():
    Key = tk_backend.Key
    ctrl = frozenset({"ctrl"})
    assert tk_backend.key_from("equal", "", 4) == Key("=", ctrl)
    assert tk_backend.key_from("minus", "\x1f", 4) == Key("-", ctrl)          # a control code: by its key
    assert tk_backend.key_from("plus", "+", 5) == Key("+", ctrl | {"shift"})
    assert tk_backend.key_from("KP_Add", "", 4) == Key("+", ctrl)
    assert tk_backend.key_from("KP_Subtract", "", 4) == Key("-", ctrl)
    assert tk_backend.key_from("0", "", 4) == Key("0", ctrl)


class _KeyEvent:
    def __init__(self, keysym, char, state, keycode, time):
        self.keysym, self.char, self.state, self.keycode, self.time = keysym, char, state, keycode, time


def test_a_held_key_repeats_its_press_alone_and_its_release_keeps_its_presss_name(platform, monkeypatch):
    """X11 repeats a held key as a release and a press with the same
    timestamp: no KeyUp for those. Shift let go before the key: its release
    types =, but it is the release of the + that was pressed."""
    got = []
    monkeypatch.setattr(platform, "send", got.append)
    platform.on_key(_KeyEvent("plus", "+", 1, 21, 100))
    for t in (600, 630):                                         # two repeats
        platform.on_key_up(_KeyEvent("plus", "+", 1, 21, t))
        platform.on_key(_KeyEvent("plus", "+", 1, 21, t))
        platform.root.update_idletasks()
    plus = tk_backend.Key("+", frozenset({"shift"}))
    assert got == [plus, plus, plus]
    platform.on_key_up(_KeyEvent("equal", "=", 0, 21, 700))     # let go, Shift first
    platform.root.update_idletasks()
    assert got[-1] == tk_backend.KeyUp("+") and len(got) == 4
    platform.on_key(_KeyEvent("x", "x", 0, 53, 800))            # a key whose release is not wanted
    platform.on_key_up(_KeyEvent("x", "x", 0, 53, 850))
    platform.root.update_idletasks()
    assert got[-1] == tk_backend.Key("x") and len(got) == 5


def test_every_key_ends_in_the_handler_so_tks_own_bindings_never_see_it(platform, monkeypatch):
    """On Windows Tk's bindings for all windows hand Alt and F10 to the
    system, which then waits for a key for the window's own menu."""
    monkeypatch.setattr(platform, "send", lambda ev: None)
    for keysym in ("Alt_L", "F10", "s", "Win_L"):              # the last is no key of Pixel Deck's
        assert platform.on_key(_KeyEvent(keysym, "", 0, 64, 10)) == "break"
        assert platform.on_key_up(_KeyEvent(keysym, "", 0, 64, 20)) == "break"
    platform.root.update_idletasks()


def test_on_windows_num_lock_is_not_alt_and_alt_has_tks_own_bit():
    """Tk's 0x8 is Alt on X and Num Lock on Windows, where it is on most of
    the time: every key would arrive as Alt with that key."""
    key = tk_backend.key_from
    assert key("s", "s", 0x8, on_windows=True) == tk_backend.Key("s")
    assert key("s", "s", 0x8, on_windows=False) == tk_backend.Key("s", frozenset({"alt"}))
    assert key("f", "f", 0x20000, on_windows=True) == tk_backend.Key("f", frozenset({"alt"}))
    assert key("f", "f", 0x20008, on_windows=True) == tk_backend.Key("f", frozenset({"alt"}))
    assert key("Left", "", 0x20001, on_windows=True) == tk_backend.Key("Left", frozenset({"alt", "shift"}))


def test_on_windows_a_character_typed_with_alt_gr_is_that_character():
    """Windows reports AltGr as Ctrl and Alt held together. A key that
    types a character with it (@ or { on many keyboards) types it; one
    that types none is Ctrl+Alt with that key."""
    key = tk_backend.key_from
    assert key("at", "@", 0x20004, on_windows=True) == tk_backend.Key("@")
    assert key("a", "", 0x20004, on_windows=True) == tk_backend.Key("a", frozenset({"ctrl", "alt"}))
    assert key("Left", "", 0x20004, on_windows=True) == tk_backend.Key("Left", frozenset({"ctrl", "alt"}))


class _WheelEvent:
    type = None

    def __init__(self, delta):
        self.delta, self.x, self.y, self.state = delta, 10, 10, 0


def test_a_wheel_notch_is_a_step_and_a_touchpads_small_turns_add_up_to_one(platform, monkeypatch):
    got = []
    monkeypatch.setattr(platform, "send", got.append)
    platform.wheel = 0
    turns = lambda: [ev for ev in got if isinstance(ev, tk_backend.Wheel)]
    platform.on_wheel(_WheelEvent(120))                           # a notch away: one step in
    platform.on_wheel(_WheelEvent(-240))                          # two notches at once
    assert len(turns()) == 3
    del got[:]
    for _ in range(7):                                            # a touchpad: 7 x 30 is one notch and most of another
        platform.on_wheel(_WheelEvent(30))
    assert len(turns()) == 1
    platform.on_wheel(_WheelEvent(-30))                           # turned back: what was left over is dropped
    platform.on_wheel(_WheelEvent(-30))
    assert len(turns()) == 1
    platform.on_wheel(_WheelEvent(-60))
    assert len(turns()) == 2
    platform.wheel = 0


def test_the_desktops_own_calls_are_the_same_on_both_systems():
    """`tk_backend` asks `windows` or `linux` for the same things by the
    same names."""
    for name in ("NAME", "prepare", "clipboard_route", "put_image", "get_image", "set_relaunch",
                 "clear_relaunch"):
        assert hasattr(tk_backend.linux, name) and hasattr(tk_backend.windows, name), name
    assert tk_backend.DESKTOP is (tk_backend.windows if sys.platform == "win32" else tk_backend.linux)


def test_no_clipboard_tool_is_started_while_the_clipboard_holds_this_programs_text(platform, monkeypatch):
    """The tool would wait for this window's answer while this window waits
    for the tool. The clipboard here is a stand-in, so that the test does not
    replace what the person at this machine copied."""
    class Clipboard:
        owner = "another program"
        asked = 0

        def clipboard_clear(self):
            self.owner = "pixeldeck"

        def clipboard_append(self, text):
            pass

        def winfo_id(self):
            return 1

        @property
        def tk(self):
            return self

        def call(self, *words):
            if words == ("tk", "appname"):
                return "pixeldeck"
            assert words == ("selection", "get", "-selection", "CLIPBOARD", "-type", "TK_APPLICATION")
            self.asked += 1
            if self.owner is None:
                raise tk_backend.tk.TclError("CLIPBOARD selection doesn't exist")
            return self.owner

    root = Clipboard()
    monkeypatch.setattr(platform, "root", root)
    monkeypatch.setattr(platform, "offered_text", False)
    monkeypatch.setattr(tk_backend, "WINDOWS", False)
    monkeypatch.setattr(tk_backend.DESKTOP, "get_image", lambda window: b"picture")
    monkeypatch.setattr(tk_backend.DESKTOP, "get_file", lambda window: "/a.png")
    both = lambda: (platform.get_clipboard_image(), platform.get_clipboard_file())
    assert both() == (b"picture", "/a.png") and root.asked == 0      # this program has copied no text
    for owner in (None, "another program"):                         # not a Tk program, and another Tk program
        platform.put_clipboard_text("words")
        assert both() == (None, None)
        root.owner, root.asked = owner, 0
        assert both() == (b"picture", "/a.png") and root.asked == 1  # asked only once after the change


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows clipboard")
def test_on_windows_a_picture_put_on_the_clipboard_comes_back_byte_for_byte(platform):
    from pixeldeck.pixels import png
    from pixeldeck.pixels.surface import Image
    img = Image(3, 2, bytes(v for n in range(6) for v in (10 * n, 20 * n, 30 * n, 255)))
    data = png.write_rgba(img, extra=[(b"pdOB", b"the objects travel inside")])
    platform.put_clipboard_image(data)
    assert platform.get_clipboard_image() == data
    assert platform.get_clipboard_text() is None                 # a picture took the clipboard over
    # Another program's bitmap, with no PNG beside it, comes back as a PNG of the same pixels.
    windows = tk_backend.windows
    with windows._Clipboard(platform.window_handle()) as opened:
        assert opened
        windows.libs().user32.EmptyClipboard()
        assert windows._set(windows.CF_DIB, windows.dib_from_png(data))
    back = png.read(platform.get_clipboard_image())
    assert (back.w, back.h, back.data) == (img.w, img.h, img.data)
    platform.put_clipboard_text("words")
    assert platform.get_clipboard_image() is None and platform.get_clipboard_text() == "words"


def test_the_real_window_answers_every_call_the_file_boxes_make(platform, tmp_path):
    """The platform is the window and the disk in one object: nothing the
    window keeps for itself may stand in the way of a call about files."""
    folder = str(tmp_path).replace("\\", "/")
    (tmp_path / "talk.pdeck").write_bytes(b"x")
    (tmp_path / ".cache").mkdir()
    assert platform.list_dir(folder) and platform.is_dir(folder)
    assert platform.join(folder, "talk.pdeck") == folder + "/talk.pdeck"
    assert platform.exists(folder + "/talk.pdeck") and not platform.exists(folder + "/none.pdeck")
    assert platform.is_hidden(folder + "/.cache") and not platform.is_hidden(folder + "/talk.pdeck")
    assert platform.read(folder + "/talk.pdeck") == b"x"
    assert platform.display_path(platform.home()) == "~"


# -- a window smaller than the canvas ---------------------------------------------------------------
def test_a_window_smaller_than_the_canvas_shows_the_middle_of_the_canvas_without_an_error(platform):
    from pixeldeck.pixels.scale import shown_area
    whole = (0, 0, 320, 180)
    assert shown_area(whole, 960, 540) == (0, 0, 320, 180, 0, 0)
    assert shown_area(whole, 700, 400) == (0, 0, 320, 180, 30, 20)
    assert shown_area(whole, 200, 100) == (60, 40, 260, 140, 0, 0)          # cropped on every side
    assert shown_area(whole, 319, 180) == (1, 0, 320, 180, 0, 0)
    assert shown_area((0, 0, 50, 30), 200, 100) is None                    # the area is cropped away
    assert shown_area((100, 50, 110, 60), 200, 100) == (100, 50, 110, 60, 40, 10)
    assert platform.root.minsize() == (320, 180)
    platform.resize((200, 100))
    rgb = frame(5)
    platform.show(rgb)
    for x, y in ((0, 0), (199, 99), (57, 31)):
        cx, cy = x + 60, y + 40
        assert tuple(platform.big.get(x, y)) == tuple(rgb[3 * (cy * 320 + cx):3 * (cy * 320 + cx) + 3])
    platform.resize((960, 540))


# -- the window's size after fullscreen ------------------------------------------------------------
def test_the_window_after_fullscreen_takes_its_size_from_the_monitor_that_it_filled(platform, monkeypatch):
    assert tk_backend.window_size(1920, 1080) == (960, 540)
    assert tk_backend.window_size(5760, 2160) == (1920, 1080)      # a 4K and a 1080p monitor side by side
    assert tk_backend.window_size(640, 360) == (320, 180)
    assert tk_backend.window_size(400, 300) == (320, 180)          # never smaller than the canvas
    for name in ("monitor", "window", "want", "seen"):
        monkeypatch.setattr(platform, name, getattr(platform, name))    # put back afterward
    monkeypatch.setattr(platform, "fullscreen", True)
    monkeypatch.setattr(platform, "window", tk_backend.window_size(5760, 2160))
    monkeypatch.setattr(platform, "want", None)
    for monitor, window in (((1920, 1080), (960, 540)), ((1366, 768), (640, 360)), ((3840, 2160), (1920, 1080))):
        platform.seen = monitor
        platform.settle()
        assert platform.window == window and platform.monitor[2:] == monitor
        assert platform.window_geometry().startswith(f"{window[0]}x{window[1]}+")
    platform.resize((960, 540))


# -- the pointer in the bars ---------------------------------------------------------------------------
class _MouseEvent:
    def __init__(self, x, y, kind="Motion", state=0, num=1):
        self.x, self.y, self.state, self.num = x, y, state, num
        self.type = getattr(tk_backend.tk.EventType, kind)


def test_the_pointer_moves_freely_and_over_the_bars_the_arrow_shows_in_its_place(platform, monkeypatch):
    sent = []
    monkeypatch.setattr(platform, "send", sent.append)
    monkeypatch.setattr(platform, "warp_to", lambda *args: pytest.fail("the mouse moved the system pointer"))
    platform.resize((700, 400))                       # 2x, with bars of 30 and 20 pixels
    for fullscreen in (False, True):
        monkeypatch.setattr(platform, "fullscreen", fullscreen)
        platform.on_motion(_MouseEvent(5, 100))       # over the bars: the arrow, at the pointer
        assert sent[-1] == Leave(bars=True, at=(-13, 40)) and platform.arrow_at == (5, 100)
        assert not platform.outside and str(platform.root.cget("cursor")) == "none"
        platform.on_motion(_MouseEvent(3, 100))       # each movement there restarts the idle time
        assert sent[-1] == Leave(bars=True, at=(-14, 40)) and platform.arrow_at == (3, 100)
        platform.on_motion(_MouseEvent(100, 100))     # back over the canvas
        assert sent[-1] == MouseMove(35, 40, frozenset()) and platform.arrow_at is None
        platform.on_motion(_MouseEvent(5, 100, state=0x100))           # a drag over the bars: at the edge
        assert sent[-1] == MouseMove(0, 40, frozenset()) and platform.arrow_at == (5, 100)
        platform.on_motion(_MouseEvent(-20, 100, state=0x100))         # past the window: the system pointer
        assert sent[-1] == MouseMove(0, 40, frozenset()) and platform.arrow_at is None
        assert platform.outside and str(platform.root.cget("cursor")) == ""
        platform.on_button(_MouseEvent(-20, 100, kind="ButtonPress"))  # a press there is at the edge too
        assert sent[-1] == MouseDown(0, 40, 1, frozenset())
        platform.on_motion(_MouseEvent(100, 100))
        assert not platform.outside and str(platform.root.cget("cursor")) == "none"
    platform.on_motion(_MouseEvent(5, 100))
    platform.on_leave(None)                           # out of the window
    assert sent[-1] == Leave() and platform.arrow_at is None


def test_the_click_that_gives_the_window_the_focus_does_nothing_else(platform, monkeypatch):
    sent, clock = [], [1000]
    monkeypatch.setattr(platform, "send", sent.append)
    monkeypatch.setattr(platform, "now", lambda: clock[0])
    monkeypatch.setattr(platform, "clicks", tk_backend.FocusClicks())
    platform.resize((700, 400))

    def click(num=1):
        """A press, a drag and the release: the buttons that the program is told of."""
        del sent[:]
        platform.on_button(_MouseEvent(100, 100, kind="ButtonPress", num=num))
        platform.on_motion(_MouseEvent(120, 100, state=0x100))
        platform.on_release(_MouseEvent(120, 100, kind="ButtonRelease", num=num))
        assert sum(isinstance(ev, MouseMove) for ev in sent) >= 1             # the pointer follows the mouse
        return [type(ev) for ev in sent if isinstance(ev, (MouseDown, MouseUp))]

    both = [MouseDown, MouseUp]
    assert click() == both                            # a window that just opened
    for num in (1, 3):
        platform.on_focus_out(None)                   # the press is reported before the focus
        assert click(num) == []
        platform.on_focus_in(None)
        assert click(num) == both                     # the next click works, however soon
        platform.on_focus_out(None)                   # the focus is reported before the press
        platform.on_focus_in(None)
        clock[0] += 20
        assert click(num) == [] and click(num) == both
    platform.on_focus_out(None)                       # Alt+Tab back, and then a click
    platform.on_focus_in(None)
    clock[0] += tk_backend.FOCUS_CLICK_MS + 1
    assert click() == both
    platform.on_focus_out(None)                       # a system that never reports the new focus
    assert click() == [] and click() == both


def test_the_arrow_over_the_bars_is_the_apps_pointer_in_the_bars_color(platform, monkeypatch):
    from pixeldeck.app.app import App

    class Stub:
        mode = "editor"
        bars_pointer = App.bars_pointer

    platform.resize((700, 400))                       # 2x
    monkeypatch.setattr(platform, "app", Stub())
    monkeypatch.setattr(platform, "settled", True)
    platform.set_backdrop((64, 64, 64))
    platform.place_arrow((5, 100))                    # the arrow: its hot spot at its top-left corner
    image = platform.arrow_image
    assert platform.view.itemcget(platform.arrow, "state") == "normal"
    assert platform.view.coords(platform.arrow) == [5, 100]
    assert (image.width(), image.height()) == (18, 18)
    assert image.transparency_get(0, 0)               # the hot spot is left clear
    assert tuple(image.get(2, 2)) == (160, 160, 160)  # the fill, halfway to white
    Stub.mode = "present"                             # the laser dot: centered on its hot spot
    platform.place_arrow((50, 100))
    image = platform.arrow_image
    assert (image.width(), image.height()) == (14, 14)
    assert platform.view.coords(platform.arrow) == [44, 94]
    assert tuple(image.get(6, 6)) == (255, 32, 32) and image.transparency_get(0, 0)
    platform.place_arrow(None)
    assert platform.view.itemcget(platform.arrow, "state") == "hidden"
    platform.set_backdrop((0, 0, 0))
    monkeypatch.setattr(platform, "redraw", lambda: None)
    monkeypatch.setattr(platform.root, "mainloop", lambda: None)
    platform.run(None)                                # the window's motion goes to on_motion
    try:
        assert "on_motion" in platform.root.bind("<Motion>")
        assert "on_leave" in platform.root.bind("<Leave>")
    finally:
        for sequence in platform.root.bind():
            platform.root.unbind(sequence)
