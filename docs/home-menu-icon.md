# A shortcut on the home menu shows only a loading icon

**The cause is not proved.** Seen on 2026-12-31 with sphaira's shortcuts:

- Firmware 20.5.0: the tile of one program showed the loading icon for ever. Its icon was a 256x256 baseline JPEG with 4:4:4 colour; two programs
  with 4:2:0 worked.
- Firmware 20.1.5, no shortcut before: the same program with a 4:2:0 icon got a good shortcut.
- Firmware 20.5.0, made again over the broken shortcut with the 4:2:0 icon: still broken. The tile has no name, its options are grey, and a start
  ends with error 2123-0011. So the console reads none of the shortcut's data, not only no icon.

**Suspicion:** sphaira numbers a shortcut by the program's path. `install_forwader_internal` in its `owo.cpp` writes the new files and then calls
`nsDeleteApplicationEntity` for the same number, which may delete the new files too when a shortcut exists already. Test: delete the
broken tile, make the shortcut again, look.

1. Look for an existing tile first. Do not make a shortcut over an existing one; the owner deletes the old one before.
2. Keep the program's path: another path makes a second tile.
3. Use a 256x256 baseline JPEG with 4:2:0 colour and no metadata, the format that is known to work.
   `python3 scripts/read_nro_assets.py mygame.nro` should say `<baseline 256x256 3 parts ['2x2', '1x1', '1x1']>`. ImageMagick writes 4:4:4 at quality 90
   and above unless it gets `-sampling-factor 4:2:0`. `python3 scripts/replace_nro_icon.py mygame.nro icon.jpg mygame-icon.nro` changes only the icon.
