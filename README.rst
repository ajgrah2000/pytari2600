# pytari2600
python based atari 2600 emulator

Python atari2600 emulator
=========================
|license| |build| |coverage|

Atari2600 emulator written in Python.

The emulator is written based on information from the following documents: 

  Atari 2600 TIA Hardware Notes, by Andrew Towers
  http://www.atarihq.com/danb/files/TIA_HW_Notes.txt
  Stella programmer's guide, by Steve Write

  Atari 2600 TIA Schematics.
  http://www.atariage.com/2600/archives/schematics_tia/index.html

  Stella Atari 2600 Emulator (reference for the audio module rewrite).
  https://github.com/stella-emu/stella

Module dependencies:
   pygame (1.9.1)
   numpy (optional)
   pyglet (optional, not fully supported)

Create package:
   python setup.py sdist
Install:
   python setup.py install 
Run (show help):
   python -m pytari2600

   usage: pytari2600.py [-h] [-d] [-r REPLAY_FILE] [-s STOP_CLOCK]
                        [-c {default,pb,mnet,cbs,e,fe,super,f4,single_bank}]
                        [-g {pyglet,pygame}] [--cpu {cpu,cpu_gen}]
                        [-a {pygame,wav,tia_dummy}] [-n]
                        cartridge_name

Keys
====
arrow keys - move
z - Fire button
s - Select
r - Reset
1 - difficulty
2 - difficulty
[ - save state (if -r has been specified)
] - restore state (if -r has been specified)
F12 - Toggle debugger (auto-pauses emulation)
F11 - Single-step CPU instruction (while paused)

Debugger
========
Press F12 during emulation to open the interactive debugger in a separate window.
The emulator automatically pauses when the debugger opens, and resumes when closed.

Views (press Tab to cycle):

- **Main** - CPU registers (A, X, Y, SP, PC, status flags) with change highlighting, plus a quick RAM view.
- **Memory** - Full hex dump of RIOT RAM ($0080-$00FF), stack ($0100-$01FF), and ROM with ASCII column.
- **Sprites** - Graphical display of Player 0/1 sprite shapes reconstructed from GRP writes, plus missile, ball, and playfield state.
- **TIA** - TIA register values and state.
- **ROM** - Full ROM viewer/editor with bank switching support.

Debugger keys:

- F12 - Close debugger (resumes emulation)
- F11 - Execute one CPU instruction (single-step)
- Tab - Cycle through views
- P - Toggle pause/resume
- D - Dump full memory state to file
- Up/Down - Scroll or move cursor
- PgUp/PgDn - Scroll by page
- Home/End - Jump to start/end

ROM editor keys (ROM view only):

- Arrow keys - Navigate cursor
- Enter - Start editing byte at cursor
- 0-9, A-F - Enter hex digits (high nibble, then low nibble commits)
- Escape - Cancel edit
- B - Cycle through ROM banks

Audio
=====
The audio module uses a Stella-accurate TIA audio engine, ported from the
Stella Atari 2600 emulator's AudioChannel implementation. It uses the
two-phase shift register clocking model (phase0/phase1) with batch-optimized
processing, producing audio samples at ~31.4 kHz (2 samples per scanline).

Audio is disabled by default. Use ``-a pygame`` to enable real-time audio output:

python -m pytari2600 -a pygame myrom.bin

Audio drivers:

- ``pygame`` - Real-time audio output through pygame.mixer (16-bit stereo PCM)
- ``wav`` - Record audio to ``pytari.wav`` file for offline analysis
- ``tia_dummy`` - Silent (default)

Example startup
===============

python -m pytari2600 myrom.bin

With audio enabled:
python -m pytari2600 -a pygame myrom.bin

For different cartridge type:
python -m pytari2600 -c cbs my_cbs_rom.bin

Save audio to 'pytari.wav' file:
python -m pytari2600 -a wav my_cbs_rom.bin

pypy -m pytari2600 my_cbs_rom.bin


Issues:

'FUTURE_PIXELS' is used to scan ahead of the current time, effectively delays changes to graphics registers.  Unfortunately the delay are apparently register specific, and as roms use the registers differently, the delays matter.  I think it's only an issue for player graphics that are changed during the first 8 pixels after the 'resp' location. 

Generally setting 'FUTURE_PIXELS' between 1-9 will be fairly stable for a particular rom, but is a fudge.


TODO:
    - Cartridge auto detection (I'd like to determine the style of cartridge by
      it's contents, ie detect the bank switching mechanism and RAM)
    - More undocumented opcodes (I've generally added op-codes as I encounter them).
    - Pick another name, 'pytari' appears to be used for another python atari
      emulator, so 'pytari2600' isn't particularly original.
    - Ensure that creating the setup.py package hasn't broken anything.

Credits
=======
Debugger, audio module rewrite, and ROM editor created using
`Anthropic Claude Code <https://claude.ai>`_ in collaboration with Chipshift.


.. |license| image:: https://img.shields.io/badge/license-MIT-blue.svg
   :target: https://raw.githubusercontent.com/agraham/pytari2600/master/LICENSE
   :alt: MIT License

.. |build| image:: https://travis-ci.org/ajgrah2000/pytari2600.svg?branch=master
   :target: https://travis-ci.org/ajgrah2000/pytari2600
   :alt: Continuous Integration

.. |coverage| image:: https://coveralls.io/repos/github/ajgrah2000/pytari2600/badge.svg?branch=master
   :target: https://coveralls.io/github/ajgrah2000/pytari2600?branch=master
   :alt: Coverage
