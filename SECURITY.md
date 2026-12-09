# Security

## Reporting a problem

Please report security problems privately through GitHub's private
vulnerability reporting: open the repository's **Security** tab, then
choose **Report a vulnerability**. Please do not open a public issue for
a security problem. Describe what you found and how to reproduce it. You
will receive a reply, and a fix will be released as soon as it is ready.

## What Pixel Deck trusts

- **Pixel Deck uses the network only when you ask it to.** Help > About
  Pixel Deck... > Check for updates and the `pixeldeck --update` command
  both download the latest release from this repository's GitHub releases
  over HTTPS. No other part of the program uses the network, and the
  program never sends any information about you or your decks.
- **An update is trusted because of its source.** The installer checks
  each download against the `SHA256SUMS` file published with the release,
  which proves that the download arrived complete. It does not prove who
  made the download, because the checksums come from the same place as the
  download. As a result, anyone who could publish a release in this
  repository could install code on every machine that updates. Neither the
  releases nor the install scripts are signed.
- **Files are untrusted.** A deck, PNG, GIF or JPEG file may be damaged or
  deliberately crafted to cause harm. Pixel Deck's own file readers report
  any problem as an error message, work within fixed limits of time and
  memory, and never run anything contained in a file. A deck is refused
  if it holds an object that Pixel Deck cannot draw, or an object far
  larger than any object the editor makes. A deck that holds many large
  objects can still be slow to draw. JPEG files are read by Pillow, if
  Pillow is installed, and only by its JPEG reader.
- **Everything stays in your own folders.** The installer needs no
  administrator rights and writes only under your home folder. On Windows,
  it also writes to the part of the registry that belongs to your user
  account. The installer does not replace a file that it did not write,
  or a file that was changed after the installer wrote it. The uninstaller removes
  only the files recorded during installation, and only if those files
  are unchanged.
