# Orcs & Elves II for Symbian S60

Native S60 3rd Edition port of the BREW game, based on the `oe2-re` engine reimplementation. The Symbian port is by The.GreX Software.

**Source code only.** Bring your own matching [BREW files](gamedata/README.txt) to play. The game, translations, audio, artwork and signing keys are excluded.

## Build the engine

Install the S60 3rd Edition FP1 SDK, GCCE and Perl. Keep the checkout and SDK on the same drive. Run this command from the project root in PowerShell, substituting your SDK path.

~~~powershell
.\tools\build_s60.ps1 -Sdk 'C:\Symbian\S60_3rd_FP1' -CompileOnly
~~~

This builds `build/oe2.exe` and two registration resources using the SDK alone. See [SYMBIAN.md](SYMBIAN.md) for the local installer, data conversion and device controls.

## Features

- Native rendering at the current screen resolution, including portrait and landscape changes.
- Configurable HUD, font and softkey size on displays starting at 240×320.
- English and Russian language selection at startup and in the main menu when the language pack is installed.
- WAV playback through Symbian MMF and tools to convert the original sound resources.
- Custom BREW v10 maps with separate saves.

[Companion port on GitHub](https://github.com/new-thegrex-source/OE_BREW_SymbianPort) · [Desktop test tools](re/tools/qa/README.md)

## Credits and license

The port uses the `oe2-re` reimplementation by George (ygorz). Earlier work includes Erick194's reimplementations and resource tools and the BREW homebrew community's documentation. This project was built with AI assistance, under the direction and review of the maintainer.

The engine and tools are licensed under the [GNU General Public License v3.0](LICENSE). The original games and trademarks belong to their respective owners, including Electronic Arts, id Software and Fountainhead Entertainment. This project is independent of those companies.
