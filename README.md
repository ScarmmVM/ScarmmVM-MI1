# ScarmmVM-MI1

Play **The Secret of Monkey Island** on a 32-bit Acorn (A3020, A3000, A5000…) or in an Acorn
emulator, using [ScarmmVM](https://github.com/ScarmmVM/ScarmmVM) and **your own Amiga copy of the game**.

[![ScarmmVM running The Secret of Monkey Island on a real Acorn A3020 (YouTube)](https://img.youtube.com/vi/GjBecCQ_YKo/maxresdefault.jpg)](https://www.youtube.com/watch?v=GjBecCQ_YKo)

*The first run on real hardware: an A3020 on an LCD monitor ([watch on YouTube](https://www.youtube.com/watch?v=GjBecCQ_YKo)).*

This tool reads the four Amiga disk images and converts the game for RISC OS. The graphics
are pre-converted for VIDC, so the ARM250 does as little work as possible. It produces:

- `!Monkey`: a ready-to-run RISC OS application;
- ADFS **install floppies** that put `!Monkey` onto your hard disc.

No game data is included here; everything is made from the disk images you supply.

---

## 1. What you need

**The game.** The four Amiga disks of *The Secret of Monkey Island* as `.adf` images. The
English release, version 1.2, is tested. Others may work, and the importer will tell you if
it doesn't recognise your disks.

To make images from real Amiga floppies with a [Greaseweazle](https://github.com/keirf/greaseweazle):

```sh
gw read --format amiga.amigados monkey1.adf      # then disks 2, 3 and 4
```

An Amiga with a transfer tool works too. So does any other flux reader that writes ADFs.

**The engine.** The two scarmmvm binaries `scarmmvm,ff8` and `Installer,ff8`. Either download
them from a ScarmmVM release, or build them:

```sh
git clone https://github.com/ScarmmVM/ScarmmVM scarmmvm && cd scarmmvm
docker build -t scarmmvm-tc toolchain && ./tc make     # binaries land in build/
```

**A computer to run the importer on** (macOS, Linux or Windows) with Python 3.8 or later.
No extra Python packages are needed.

**The Acorn**, real or emulated:
- RISC OS 3.1 or later
- **4 MB of RAM**
- about **3.2 MB free** on a hard disc (or HostFS in an emulator)

## 2. Import the game

```sh
cd ..     # back to the folder holding scarmmvm
git clone https://github.com/ScarmmVM/ScarmmVM-MI1 scarmmvm-mi1 && cd scarmmvm-mi1
python3 import.py --engine ../scarmmvm/build  monkey1.adf monkey2.adf monkey3.adf monkey4.adf
```

The disk images can be given in any order. It takes about 30 seconds:

```
Reading disk images
  monkey1.adf: disk 1 ("Monkey1")
  ...
Converting game data
Packaging for RISC OS
  application: out/!Monkey
  out/disks/monkey1_f.adf: 41 files, 1499 KB
  out/disks/monkey2_f.adf: 51 files, 1488 KB
Done: 2 install floppies in out/disks
```

Options:
- `--out DIR` writes somewhere other than `out/`.
- `--display 5:4` sets the screen shape for a VGA monitor or LCD: `4:3` (the default),
  `5:4` for 1280×1024 LCDs, `Letterbox`, or `13` for plain mode 13. It only matters on
  VGA monitors and LCDs (a TV-resolution monitor always gets mode 13), and you can change it
  later in `!Monkey.!Run` (`Set ScarmmVM$Display 5:4`).
- `--jumps` adds start-point shortcuts for testing (see section 4).
- `--lift 3` brightens the darkest colours. Use it for **Arculator**, which shows the darkest
  colour levels as black (night scenes look almost black without it). Leave it off for a
  real machine: it costs colour accuracy and makes dark browns look washed out.
- `--format E` makes 800K double-density floppies (5 disks) for machines whose drive
  can't read 1.6 MB HD disks. The A3020, A4000 and A5000 read HD disks. The A3000 and the
  A300/A400 series need E format.

Then follow **3a** for an emulator or **3b** for a real machine.

## 3a. In an emulator (Arculator, RPCEmu…)

Most emulators share a folder on your computer with RISC OS through **HostFS**.

1. For Arculator, import with `--lift 3` (see section 2); other emulators may not need it.
2. Copy the whole `out/!Monkey` folder into the emulator's HostFS folder. For Arculator,
   that's the `hostfs` folder next to the program. Keep the `,feb` and `,ff8` endings on the
   file names: HostFS uses them as RISC OS filetypes.
3. Set up the emulated machine with an ARM250 or faster CPU, **4 MB RAM** and RISC OS 3.1x.
   For Arculator, pick the A3020 or A5000 preset, or set the memory to 4 MB.
4. In RISC OS, click the HostFS icon on the icon bar and double-click `!Monkey`.

You need a RISC OS ROM image for the emulator. Use one dumped from your own machine.

Alternatively, attach `out/disks/monkey1_f.adf` as the emulated floppy and install onto an
emulated hard disc as in 3b.

## 3b. On a real Acorn with a hard disc

**Write the floppies.** With a Greaseweazle, using high-density disks (or `--format E` and
DD disks):

```sh
gw write --format acorn.adfs.1600 out/disks/monkey1_f.adf
gw write --format acorn.adfs.1600 out/disks/monkey2_f.adf
# for E format:  gw write --format acorn.adfs.800 out/disks/monkey1_e.adf   (etc.)
```

Label them *Monkey1*, *Monkey2*… A disk formatted at 720K or 1.44M on a PC or Amiga can be
reused: the write re-formats it. HD disks must not have the density hole taped over.

Any other way of writing an ADF image to a floppy works too, such as an ADF writer on the
Acorn, or a USB floppy emulator (Gotek) loaded with the images.

**Install.** On the Acorn:

1. Put *Monkey1* in the drive, open the floppy (click the drive icon) and double-click
   **`!Install`**.
2. Swap disks when asked. The installer copies everything to **`ADFS::4.$.!Monkey`**,
   which is the IDE hard disc on an A3020, A4000 or A5000.
3. When it says it has finished, open your hard disc and double-click `!Monkey`.

For a different destination (another drive, a SCSI disc, a subdirectory), run the installer
from the command line (F12) and name the destination:

```
*Run ADFS::0.$.!Install SCSI::4.$.Games.!Monkey
```

**Other transfer routes.** If your Acorn is on a network, or has a CF/SD card adaptor or a
Zip drive, you can copy `out/!Monkey` across directly. The filetypes must survive the copy:
`!Run` must be an Obey file (FEB) and `scarmmvm` must be Absolute (FF8). Many tools read
the `,xxx` filename endings and set the types for you (LanMan98 and SparkFS, for example).
Otherwise set them by hand, e.g. `*SetType !Run Obey` and `*SetType scarmmvm Absolute`.

## 4. Playing

| | |
|---|---|
| Mouse | As in the original game: pick a verb, then click on things |
| Escape | Skip a cutscene (when the game allows it) |
| `.` | Skip the current line of dialogue |
| F5 | Save / load / quit menu (saves go in `!Monkey.Data.Saves`) |
| F10 | Show / hide the performance numbers at the top of the screen |
| Ctrl-Q | Quit to RISC OS at once |

F10 shows frames per second and timings at the top of the screen. The game runs at up to
10 frames per second.

### Jumping to a later point (for testing)

The game has the start-up codes LucasArts' testers used. Give one when starting it, from the
command line (F12):

```
*Run ADFS::4.$.!Monkey 2222
```

| Code | Starts at |
|---|---|
| 1111, 2222, 3333 | Part II, on the ship (different inventories) |
| 2221 | Part II, the ship's galley |
| 4444 | Part III, the jungle on Monkey Island |
| 5555 | Part III, the cannibals' hut |
| 6565, 7777 | Part III, the beach |
| 6666 | Part III, the giant monkey head |
| 8888, 8989 | Part IV, the cliffs / the church |
| 666, 555, 800 | Part I: the SCUMM Bar, the bridge, the treasure |
| 901–920 | Part I: each screen of the forest |
| other numbers | that room (by number), with Guybrush in it |

Or import with `--jumps`: `!Monkey` then holds a `Jumps` folder (Shift-double-click `!Monkey`
to open it) with an Obey file for each point (Bar, Kitchen, Bridge, Forest, Treasure, Ship,
Galley, Jungle, Hut, Beach, MonkeyHead, Cliffs, Church). Double-click one to start there.

These skip the intro and set up only what each test point needs, so the game state after a
jump is not always consistent. Save before experimenting.

Copy protection: the Amiga version asks Dial-A-Pirate questions at the start. As in
ScummVM, that check is skipped.

## Troubleshooting

- **The picture is squashed, stretched or doesn't fill the screen** on a VGA monitor or LCD:
  change `ScarmmVM$Display` in `!Monkey.!Run` (Shift-double-click `!Monkey`, then open
  `!Run` in a text editor): `4:3` for 4:3 screens, `5:4` for 1280×1024 LCDs. The monitor
  should report 640×480 at 60 Hz; if it says 640×350, the line is set to `13`.
- **"Application needs at least 2500K"** or "No room": quit other applications, or
  shrink the RAM disc and font cache in the Task Manager. The game needs 4 MB in total.
- **The importer says a file is missing, or doesn't recognise a disk**: check that the
  image is an 880K Amiga ADF (901,120 bytes) and reads cleanly. Bad sectors from a worn
  floppy are the usual cause, so try reading it again.
- **No sound / sound stutters**: please report it. As a stop-gap, `*Set ScarmmVM$NoSound 1`
  before running turns sound off, but the game loses a lot without its music, so this is
  only a workaround.
- **Colours look too dark or washed out**: dark scenes nearly black means the display
  crushes the darkest levels (Arculator does): import again with `--lift 3`. Washed-out
  browns mean the lift is on but not needed: import without it. VIDC's 256-colour mode can't
  show every Amiga palette exactly; each room is fitted to the best 16 base colours, and about
  94% of pixels come out exact. `python3 tools/compare.py <extracted dir> <out> bar` shows
  the Amiga and A3020 colours of a room side by side.

## For developers

`tools/` holds the conversion code and some inspection tools:

| | |
|---|---|
| `scumm/v4.py` | reader for SCUMM v4 data: index, rooms, objects, costumes, scripts |
| `scumm/disasm.py`, `disasm.py` | script disassembler (`disasm.py stats`, `room N`, `global N`) |
| `mkrooms.py`, `acorn/vidc.py` | room conversion and the VIDC palette fitting |
| `compare.py` | Amiga vs A3020 colour comparison images for rooms, at chosen lifts |
| `mkdata.py` | builds the engine's `Data` directory |
| `mkinstall.py` | builds `!Monkey` and the install floppies |
| `acorn/adfs.py`, `acorn/adfs_read.py` | ADFS E/F (new map) floppy image writer and an independent reader that checks it |
| `adfextract.py` | AmigaDOS ADF reader |
| `dumprooms.py`, `dumpobjects.py`, `dumpcostume.py` | export graphics as PNG for inspection |

These tools need data extracted from the game, e.g. `python3 tools/adfextract.py monkey1.adf ex/disk1`.

## Thanks

- **In memory of Chris Curry**, who co-founded Acorn Computers with Hermann Hauser.
- **Sophie Wilson** and **Steve Furber**, who designed the ARM processor (and the BBC Micro
  before it). ScarmmVM runs on the ARM250 in the A3020, a descendant of their 1985 design.

## Credits and licence

*The Secret of Monkey Island* was created by **Ron Gilbert** at Lucasfilm Games, with Tim
Schafer and Dave Grossman. This tool only converts the copy of the game you own.

The music was composed by **Michael Land**, with **Barney Jones** and **Andy Newell** of
earwax productions and **Patric Mundy**. The Amiga version's sounds and music, which
ScarmmVM plays, are by **Chris Hülsbeck** and **Rudolf Stember** of Rainbow Arts.

GNU General Public License, version 3 or later (see `LICENSE`). Parts of the data reader
follow ScummVM's SCUMM engine, such as the Amiga fixed palette.

*Monkey Island* is a trademark of Lucasfilm Ltd. This is an independent project, not
affiliated with or endorsed by Lucasfilm, LucasArts or Disney. It includes no game data:
you need your own copy of the game.
