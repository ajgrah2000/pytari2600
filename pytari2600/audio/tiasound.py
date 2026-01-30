"""TIA Sound module - Stella-accurate audio emulation.

Based on the audio implementation from the Stella Atari 2600 emulator:
https://github.com/stella-emu/stella

The TIA chip produces audio through two independent channels, each with:
- AUDC (control/distortion, 4-bit)
- AUDF (frequency divider, 5-bit)
- AUDV (volume, 4-bit)

Each channel uses a two-phase clocking scheme with shift registers to
generate various waveforms (square waves, noise, etc.).
"""

import math


class AudioChannel(object):
    """Single TIA audio channel.

    Direct port of Stella's AudioChannel class.
    Uses phase0/phase1 two-phase clocking with noise and pulse shift registers.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self.audc = 0
        self.audf = 0
        self.audv = 0

        self.clock_enable = False
        self.noise_feedback = False
        self.noise_counter_bit4 = False
        self.pulse_counter_hold = False

        self.div_counter = 0
        self.pulse_counter = 0
        self.noise_counter = 0

    def phase0(self):
        """Phase 0: compute feedback values and update frequency divider."""
        if self.clock_enable:
            self.noise_counter_bit4 = bool(self.noise_counter & 0x01)

            audc_low = self.audc & 0x03

            # Determine pulse counter hold
            if audc_low <= 0x01:
                self.pulse_counter_hold = False
            elif audc_low == 0x02:
                self.pulse_counter_hold = (self.noise_counter & 0x1e) != 0x02
            elif audc_low == 0x03:
                self.pulse_counter_hold = not self.noise_counter_bit4

            # Determine noise feedback
            if audc_low == 0x00:
                self.noise_feedback = (
                    bool((self.pulse_counter ^ self.noise_counter) & 0x01) or
                    not (self.noise_counter or (self.pulse_counter != 0x0a)) or
                    not (self.audc & 0x0c)
                )
            else:
                self.noise_feedback = (
                    (bool(self.noise_counter & 0x04) ^ bool(self.noise_counter & 0x01)) or
                    self.noise_counter == 0
                )

        # Update frequency divider
        self.clock_enable = (self.div_counter == self.audf)

        if self.div_counter == self.audf or self.div_counter == 0x1f:
            self.div_counter = 0
        else:
            self.div_counter += 1

    def phase1(self):
        """Phase 1: update noise and pulse shift registers."""
        if self.clock_enable:
            audc_high = self.audc >> 2

            # Determine pulse feedback
            if audc_high == 0x00:
                pulse_feedback = (
                    (bool(self.pulse_counter & 0x02) ^ bool(self.pulse_counter & 0x01)) and
                    (self.pulse_counter != 0x0a) and
                    bool(self.audc & 0x03)
                )
            elif audc_high == 0x01:
                pulse_feedback = not (self.pulse_counter & 0x08)
            elif audc_high == 0x02:
                pulse_feedback = not self.noise_counter_bit4
            elif audc_high == 0x03:
                pulse_feedback = not (bool(self.pulse_counter & 0x02) or not (self.pulse_counter & 0x0e))
            else:
                pulse_feedback = False

            # Update noise counter (5-bit shift register)
            self.noise_counter >>= 1
            if self.noise_feedback:
                self.noise_counter |= 0x10

            # Update pulse counter (4-bit shift register)
            if not self.pulse_counter_hold:
                self.pulse_counter = ~(self.pulse_counter >> 1) & 0x07
                if pulse_feedback:
                    self.pulse_counter |= 0x08

    def actual_volume(self):
        """Return current volume output: 0 or audv based on pulse counter."""
        return (self.pulse_counter & 0x01) * self.audv


class TIA_Sound(object):
    """Base TIA sound class - dummy driver with no audio output.

    Accepts register writes and provides save/restore state.
    Used as the default 'tia_dummy' audio driver.
    """

    CLOCKS_PER_SCANLINE = 228
    COLOR_CLOCK_RATE = 3579545  # NTSC

    def __init__(self, clocks):
        self.clocks = clocks
        self.volume = [0, 0]
        self.freq = [0, 0]
        self.waveForm = [0, 0]

    def write_audio_ctrl_0(self, data):
        self.waveForm[0] = data & 0x0f

    def write_audio_ctrl_1(self, data):
        self.waveForm[1] = data & 0x0f

    def write_audio_freq_0(self, data):
        self.freq[0] = data & 0x1f

    def write_audio_freq_1(self, data):
        self.freq[1] = data & 0x1f

    def write_audio_vol_0(self, data):
        self.volume[0] = data & 0x0f

    def write_audio_vol_1(self, data):
        self.volume[1] = data & 0x0f

    def step(self):
        pass

    def pre_write_generate_sound(self):
        pass

    def post_write_generate_sound(self):
        pass

    def handle_events(self, event):
        pass

    def get_save_state(self):
        return {
            'volume': list(self.volume),
            'freq': list(self.freq),
            'waveForm': list(self.waveForm),
        }

    def set_save_state(self, state):
        self.volume = state.get('volume', [0, 0])
        self.freq = state.get('freq', [0, 0])
        self.waveForm = state.get('waveForm', [0, 0])


class StellaAudioEngine(TIA_Sound):
    """Stella-accurate TIA audio engine.

    Implements the full two-phase audio clocking from the Stella emulator.
    Produces audio samples at ~31.4 kHz (2 samples per scanline).

    The tick() method is called for each color clock (228 per scanline).
    Phase events occur at specific clock positions:
      - phase0 at clocks 9 and 81
      - phase1 + sample creation at clocks 37 and 149

    This produces 2 audio samples per scanline, giving a natural sample rate
    of approximately 31400 Hz for NTSC (3579545 / 228 * 2).
    """

    # 2 samples per scanline at NTSC color clock rate
    SAMPLE_RATE = 31400

    def __init__(self, clocks):
        super(StellaAudioEngine, self).__init__(clocks)

        self.channel0 = AudioChannel()
        self.channel1 = AudioChannel()

        # Scanline clock counter (0-227)
        self._counter = 0

        # Track system clock for catch-up
        self._last_tick_clock = 0

        # Volume accumulation for sample averaging
        self._sum_ch0 = 0
        self._sum_ch1 = 0
        self._sum_count = 0

        # Sample buffer: list of (ch0_vol, ch1_vol) tuples
        self._sample_buffer = []
        self._max_buffer_samples = self.SAMPLE_RATE * 2  # 2 seconds

        # Non-linear mixing tables (Stella's resistor network model)
        self._build_mixing_tables()

    def _build_mixing_tables(self):
        """Build mixing lookup tables using Stella's resistance formula.

        Models the TIA's output through a resistor network:
          entry(v, vMax) = 0x7fff * (v/vMax) * (R_MAX + R*vMax) / (R_MAX + R*v)
        where R_MAX = 30.0, R = 1.0
        """
        R_MAX = 30.0
        R = 1.0

        def entry(v, v_max):
            if v == 0:
                return 0
            return int(math.floor(
                0x7fff * float(v) / float(v_max) *
                (R_MAX + R * float(v_max)) / (R_MAX + R * float(v))
            ))

        # Individual channel volume 0-15 -> Int16
        self.mixing_table_individual = [entry(i, 0x0f) for i in range(0x10)]
        # Combined two-channel volume 0-30 -> Int16
        self.mixing_table_sum = [entry(i, 0x1e) for i in range(0x1f + 1)]

    def get_samples(self, max_count):
        """Pull up to max_count samples from the buffer.

        Returns list of (ch0_volume, ch1_volume) tuples where each
        volume is in range 0-15.
        """
        n = min(max_count, len(self._sample_buffer))
        if n == 0:
            return []
        samples = self._sample_buffer[:n]
        self._sample_buffer = self._sample_buffer[n:]
        return samples

    def _catch_up(self):
        """Advance audio engine to the current system clock position.

        Uses batch processing for performance: between phase events,
        channel volume is constant, so we compute sum += volume * count
        instead of iterating per color clock. This reduces the inner loop
        from ~3.58M iterations/sec to ~63K iterations/sec.

        Phase events within each 228-clock scanline:
          clock  9: phase0 (feedback computation)
          clock 37: phase1 (shift register update) + create audio sample
          clock 81: phase0
          clock 149: phase1 + create audio sample
        """
        current = self.clocks.system_clock
        elapsed = current - self._last_tick_clock
        if elapsed <= 0:
            return

        # Cap catch-up to one frame to prevent long stalls
        max_ticks = 228 * 312
        if elapsed > max_ticks:
            elapsed = max_ticks

        # Use local variables for tight loop performance
        ch0 = self.channel0
        ch1 = self.channel1
        counter = self._counter
        sum0 = self._sum_ch0
        sum1 = self._sum_ch1
        sumct = self._sum_count
        buf = self._sample_buffer
        maxbuf = self._max_buffer_samples
        remaining = elapsed

        while remaining > 0:
            # Current volume (constant between phase1 events)
            v0 = (ch0.pulse_counter & 1) * ch0.audv
            v1 = (ch1.pulse_counter & 1) * ch1.audv

            # Find next event from current scanline position
            if counter <= 9:
                next_pos = 9
                is_phase1 = False
            elif counter <= 37:
                next_pos = 37
                is_phase1 = True
            elif counter <= 81:
                next_pos = 81
                is_phase1 = False
            elif counter <= 149:
                next_pos = 149
                is_phase1 = True
            else:
                # Past all events this scanline, advance to boundary
                ticks = 228 - counter
                if ticks <= remaining:
                    sum0 += v0 * ticks
                    sum1 += v1 * ticks
                    sumct += ticks
                    remaining -= ticks
                    counter = 0
                else:
                    sum0 += v0 * remaining
                    sum1 += v1 * remaining
                    sumct += remaining
                    counter += remaining
                    remaining = 0
                continue

            # Clocks from counter through event position (inclusive)
            ticks = next_pos - counter + 1

            if ticks <= remaining:
                # Batch-accumulate volume up to and including event clock
                sum0 += v0 * ticks
                sum1 += v1 * ticks
                sumct += ticks
                remaining -= ticks
                counter = next_pos + 1
                if counter >= 228:
                    counter = 0

                # Process the phase event
                if is_phase1:
                    ch0.phase1()
                    ch1.phase1()
                    # Create audio sample from averaged volumes
                    if sumct > 0 and len(buf) < maxbuf:
                        buf.append((sum0 // sumct, sum1 // sumct))
                    sum0 = 0
                    sum1 = 0
                    sumct = 0
                else:
                    ch0.phase0()
                    ch1.phase0()
            else:
                # Won't reach the event, accumulate remaining clocks
                sum0 += v0 * remaining
                sum1 += v1 * remaining
                sumct += remaining
                counter += remaining
                remaining = 0

        self._counter = counter
        self._sum_ch0 = sum0
        self._sum_ch1 = sum1
        self._sum_count = sumct
        self._last_tick_clock = current

    # --- Register write methods (catch up audio first) ---

    def write_audio_ctrl_0(self, data):
        self._catch_up()
        val = data & 0x0f
        self.channel0.audc = val
        self.waveForm[0] = val

    def write_audio_ctrl_1(self, data):
        self._catch_up()
        val = data & 0x0f
        self.channel1.audc = val
        self.waveForm[1] = val

    def write_audio_freq_0(self, data):
        self._catch_up()
        val = data & 0x1f
        self.channel0.audf = val
        self.freq[0] = val

    def write_audio_freq_1(self, data):
        self._catch_up()
        val = data & 0x1f
        self.channel1.audf = val
        self.freq[1] = val

    def write_audio_vol_0(self, data):
        self._catch_up()
        val = data & 0x0f
        self.channel0.audv = val
        self.volume[0] = val

    def write_audio_vol_1(self, data):
        self._catch_up()
        val = data & 0x0f
        self.channel1.audv = val
        self.volume[1] = val

    def step(self):
        """Advance audio engine to current clock. Called on every TIA access."""
        self._catch_up()

    # --- Save/restore state ---

    def get_save_state(self):
        state = super(StellaAudioEngine, self).get_save_state()
        state['audio_version'] = 2
        state['counter'] = self._counter

        for i, ch in enumerate([self.channel0, self.channel1]):
            p = 'ch%d_' % i
            state[p + 'audc'] = ch.audc
            state[p + 'audf'] = ch.audf
            state[p + 'audv'] = ch.audv
            state[p + 'clock_enable'] = ch.clock_enable
            state[p + 'noise_feedback'] = ch.noise_feedback
            state[p + 'noise_counter_bit4'] = ch.noise_counter_bit4
            state[p + 'pulse_counter_hold'] = ch.pulse_counter_hold
            state[p + 'div_counter'] = ch.div_counter
            state[p + 'pulse_counter'] = ch.pulse_counter
            state[p + 'noise_counter'] = ch.noise_counter

        return state

    def set_save_state(self, state):
        super(StellaAudioEngine, self).set_save_state(state)

        if state.get('audio_version', 1) >= 2:
            self._counter = state.get('counter', 0)

            for i, ch in enumerate([self.channel0, self.channel1]):
                p = 'ch%d_' % i
                ch.audc = state.get(p + 'audc', 0)
                ch.audf = state.get(p + 'audf', 0)
                ch.audv = state.get(p + 'audv', 0)
                ch.clock_enable = state.get(p + 'clock_enable', False)
                ch.noise_feedback = state.get(p + 'noise_feedback', False)
                ch.noise_counter_bit4 = state.get(p + 'noise_counter_bit4', False)
                ch.pulse_counter_hold = state.get(p + 'pulse_counter_hold', False)
                ch.div_counter = state.get(p + 'div_counter', 0)
                ch.pulse_counter = state.get(p + 'pulse_counter', 0)
                ch.noise_counter = state.get(p + 'noise_counter', 0)
        else:
            # Legacy save state: populate channel registers from old format
            self.channel0.audc = self.waveForm[0] & 0x0f
            self.channel1.audc = self.waveForm[1] & 0x0f
            self.channel0.audf = self.freq[0] & 0x1f
            self.channel1.audf = self.freq[1] & 0x1f
            self.channel0.audv = self.volume[0] & 0x0f
            self.channel1.audv = self.volume[1] & 0x0f
