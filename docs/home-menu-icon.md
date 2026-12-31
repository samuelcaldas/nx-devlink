# A shortcut on the home menu shows only a loading icon

sphaira copies the icon of the NRO unchanged into the shortcut. sphaira's own list can show icons that the home menu does not.

**Seen on 2026-12-31:** of three programs, the shortcuts of two worked; the third showed the loading icon for ever. The two had a 256x256 baseline JPEG with
4:2:0 colour, the third the same with 4:4:4. The same program with only its icon changed to 4:2:0 then got a shortcut that
shows its icon and starts it (firmware 20.1.5; the broken one was seen on 20.5.0).

1. Look: `python3 scripts/read_nro_assets.py mygame.nro`. The icon line should say `<baseline 256x256 3 parts ['2x2', '1x1', '1x1']>`.
2. Make a 256x256 baseline JPEG with 4:2:0 colour and no metadata. ImageMagick writes 4:4:4 at quality 90 and above unless it gets
   `-sampling-factor 4:2:0`. Compare at 4x zoom: coloured edges become softer, a little sharpening of the colour before the change helps.
   Without a new build: `python3 scripts/replace_nro_icon.py mygame.nro icon.jpg mygame-icon.nro` writes a copy with another icon and the same code.
3. Build, copy the NRO, make the shortcut again: it holds its own copy of the icon. With the same path of the
   program sphaira replaces the old one (its number comes from the path); with another path there are two.
