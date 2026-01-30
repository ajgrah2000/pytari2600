"""Pygame audio driver for TIA sound.

Uses the Stella-accurate audio engine (StellaAudioEngine) to generate
audio samples, which are converted to 16-bit stereo PCM and played
through pygame.mixer.
"""

import struct
import pygame.mixer
from . import tiasound


class PygameStretchTIA_Sound(tiasound.StellaAudioEngine):
    """Pygame audio output using Stella-accurate TIA engine.

    Audio samples produced by the engine are converted to 16-bit signed
    stereo PCM using Stella's non-linear mixing table, then queued for
    playback through pygame.mixer.
    """

    def __init__(self, clocks):
        super(PygameStretchTIA_Sound, self).__init__(clocks)

        # PCM byte buffer for converted samples
        self._pcm_buffer = bytearray()

        # Chunk size in samples for queuing to mixer (~16ms at 31.4kHz)
        self._chunk_samples = 512
        # Bytes per chunk: samples * 2 channels * 2 bytes/sample
        self._chunk_bytes = self._chunk_samples * 4

        self._init_mixer()

    def _init_mixer(self):
        """Initialize pygame mixer for 16-bit stereo output."""
        pygame.mixer.pre_init(
            frequency=self.SAMPLE_RATE,
            size=-16,       # 16-bit signed
            channels=2,     # stereo
            buffer=512
        )
        pygame.mixer.init()
        pygame.mixer.set_num_channels(2)

        self._channel = pygame.mixer.Channel(0)
        self._channel.set_volume(0.5)

    def step(self):
        """Advance audio engine and queue output to mixer."""
        super(PygameStretchTIA_Sound, self).step()
        self._queue_audio()

    def _queue_audio(self):
        """Convert buffered samples to PCM and queue for playback."""
        # Pull all available samples from engine
        buf_len = len(self._sample_buffer)
        if buf_len == 0:
            return

        samples = self.get_samples(buf_len)

        # Convert volume pairs to 16-bit stereo PCM
        mix = self.mixing_table_individual
        pcm = bytearray(len(samples) * 4)
        offset = 0
        for v0, v1 in samples:
            struct.pack_into('<hh', pcm, offset, mix[v0], mix[v1])
            offset += 4

        self._pcm_buffer.extend(pcm)

        # Queue complete chunks to mixer
        while len(self._pcm_buffer) >= self._chunk_bytes:
            if self._channel.get_queue():
                # Mixer already has a queued sound, wait
                break

            chunk = bytes(self._pcm_buffer[:self._chunk_bytes])
            self._pcm_buffer = self._pcm_buffer[self._chunk_bytes:]

            try:
                sound = pygame.mixer.Sound(buffer=chunk)
                if self._channel.get_busy():
                    self._channel.queue(sound)
                else:
                    self._channel.play(sound)
            except Exception:
                pass

        # Prevent PCM buffer from growing unbounded (~64ms max)
        max_pcm = self._chunk_bytes * 4
        if len(self._pcm_buffer) > max_pcm:
            self._pcm_buffer = self._pcm_buffer[-max_pcm:]

    def handle_events(self, event):
        pass
