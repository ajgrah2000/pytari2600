"""Alternative audio drivers for testing and debugging.

These drivers use the Stella-accurate audio engine and output
to WAV files for offline analysis.
"""

import struct
import wave
from . import tiasound


class WAV_TIA_Sound(tiasound.StellaAudioEngine):
    """Record audio to a WAV file using the Stella audio engine.

    Output is 16-bit signed stereo at the engine's native sample rate.
    Play with: aplay -f S16_LE -c 2 -r 31400 pytari.wav
    """

    def __init__(self, clocks):
        super(WAV_TIA_Sound, self).__init__(clocks)

        self._wav_output = wave.open('pytari.wav', 'w')
        self._wav_output.setparams((
            2,                  # channels (stereo)
            2,                  # sample width (16-bit = 2 bytes)
            self.SAMPLE_RATE,   # frame rate
            0,                  # nframes (unknown ahead of time)
            'NONE',             # compression type
            'not compressed'    # compression name
        ))

    def step(self):
        """Advance audio engine and write samples to WAV."""
        super(WAV_TIA_Sound, self).step()
        self._write_samples()

    def _write_samples(self):
        """Write buffered samples to the WAV file."""
        buf_len = len(self._sample_buffer)
        if buf_len == 0:
            return

        samples = self.get_samples(buf_len)

        mix = self.mixing_table_individual
        pcm = bytearray(len(samples) * 4)
        offset = 0
        for v0, v1 in samples:
            struct.pack_into('<hh', pcm, offset, mix[v0], mix[v1])
            offset += 4

        self._wav_output.writeframes(pcm)
