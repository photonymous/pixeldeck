from ...doc.objects.base import GIF
from .registry import action, alias


def _have_deck(ed):
    return ed.session.have_deck


action("file.new", "&New deck", "Ctrl+N", run=lambda ed: ed.files.new_deck())
action("file.open", "&Open...", "Ctrl+O", run=lambda ed: ed.files.open_dialog())
action("file.recent", "Open &recent", sub="recent", run=lambda ed: None)
action("file.save", "&Save", "Ctrl+S", run=lambda ed: ed.files.save())
action("file.save_as", "Save &as...", run=lambda ed: ed.files.save_as_dialog())
action("file.import", "&Import...", "Ctrl+I", run=lambda ed: ed.files.import_dialog())
# File > Export is a submenu: PNGs, GIF, PDF, HTML and Image, each label saying what
# it writes out (as short as fits beside the File menu: a test holds it there).
action("file.export_menu", "&Export", sub="export", run=lambda ed: None)
action("file.export", "All slides as &PNGs...", run=lambda ed: ed.files.export_dialog())
action("file.export_pdf", "Deck as P&DF...", run=lambda ed: ed.files.export_pdf_dialog())
# One web page that plays the deck: present mode in a browser, GIFs and all.
action("file.export_html", "Deck as &HTML...", run=lambda ed: ed.files.export_html_dialog())
# Export GIF is in the Object menu and a GIF's right-click menu too; it is
# about the selected GIF, so under File > Export it is gray until one is.
action("file.export_gif", "Export &GIF...", needs=GIF, applies=lambda ed: ed.files.gif_target() is not None,
       run=lambda ed: ed.files.export_gif_dialog())
alias("export.gif", "Selected &GIF...", of="file.export_gif")
# The selected objects, whatever they are, as one picture file.
action("file.export_image", "Selection as &image...", applies=lambda ed: ed.files.image_target() is not None,
       run=lambda ed: ed.files.export_image_dialog())
action("file.fullscreen", "&Fullscreen", "F11", checked=lambda ed: ed.app.platform.fullscreen, toggle=True,
       run=lambda ed: ed.app.toggle_fullscreen())
action("file.preferences", "&Preferences...", run=lambda ed: ed.files.preferences_dialog())
action("file.about", "A&bout Pixel Deck...", run=lambda ed: ed.files.about_dialog())
# The Help menu. `?` and `/` are the editor's own (Editor.command_key), shown
# here. In help's own boxes, `/` searches help instead (editor/help.py), so
# Search help has no key of its own. Find command keeps the pixels lifted
# by Select pixels where they are, as asking for help does.
action("help.explain", "&Explain", "?", bind=False, run=lambda ed: ed.help.key(), while_sketching=True)
action("help.search", "&Search help", run=lambda ed: ed.help.search(), while_sketching=True)
action("help.find", "&Find command", "/", bind=False, run=lambda ed: ed.find_command(),
       while_sketching=True, on_pixels=True)
action("help.keys", "&Keyboard shortcuts", run=lambda ed: ed.help.keys_page(), while_sketching=True)
# The sample decks: gray in a copy of Pixel Deck that has none, such as a pip install.
action("help.examples", "E&xamples", sub="examples", applies=lambda ed: bool(ed.app.platform.sample_decks()),
       run=lambda ed: None)
action("file.title_menu", "&Title menu", "Esc", bind=False, run=lambda ed: ed.app.open_title_menu())
action("file.quit", "&Quit", "Ctrl+Q", run=lambda ed: ed.files.quit())

# The title menu (Esc)
action("title.resume", "&RESUME", applies=_have_deck, run=lambda ed: None)
alias("title.new", "&NEW DECK", of="file.new")
alias("title.open", "&OPEN...", of="file.open")
alias("title.save", "&SAVE", of="file.save", applies=_have_deck)
alias("title.quit", "&QUIT", of="file.quit")
# title.present is defined with the slide actions, which it is another name for.
