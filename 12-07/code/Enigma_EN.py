"""
Enigma I (Wehrmacht / Luftwaffe) Cipher Machine Simulator
=========================================================

This module provides a historically accurate simulation of the 3-rotor
Enigma I electro-mechanical cipher machine used during World War II.

Signal Flow for Each Keypress:
    1. Mechanical Stepping:
       Before any electrical signal travels, the rotors advance according to
       the pawl-and-ratchet mechanism (including the double-stepping anomaly).
    2. Forward Pass (Right -> Left):
       Keyboard -> Plugboard -> Right Rotor -> Middle Rotor -> Left Rotor
    3. Reflection:
       Left Rotor -> Reflector (UKW)
    4. Backward Pass (Left -> Right):
       Reflector -> Left Rotor (inv) -> Middle Rotor (inv) -> Right Rotor (inv)
       -> Plugboard -> Lampboard

Key Cryptographic Properties:
    - Reciprocity (Involution): Because the electrical path is symmetric around
      the reflector, decrypting a ciphertext uses the exact same machine setup
      (rotors, ring settings, starting positions, and plugboard) as encryption.
    - No Self-Encryption: A letter can never encrypt to itself, because the
      reflector always routes a signal back along a different wire.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

# Standard 26-letter uppercase English/German Enigma alphabet (A=0 .. Z=25).
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALPHABET_SIZE = len(ALPHABET)


# =============================================================================
# Historical Enigma I / M3 Hardware Specifications
# =============================================================================
# Each rotor specification maps the standard alphabet A..Z to a scrambled
# output alphabet, paired with its turnover notch letter(s).
# When the rotor's visible window letter is at its notch, pressing the next
# key causes the adjacent rotor to the left to step.
HISTORICAL_ROTORS: Dict[str, Tuple[str, str]] = {
    "I":   ("EKMFLGDQVZNTOWYHXUSPAIBRCJ", "Q"),  # Turnover from Q -> R
    "II":  ("AJDKSIRUXBLHWTMCQGZNPYFVOE", "E"),  # Turnover from E -> F
    "III": ("BDFHJLCPRTXVZNYEIWGAKMUSQO", "V"),  # Turnover from V -> W
    "IV":  ("ESOVPZJAYQUIRHXLNFTGKDCMWB", "J"),  # Turnover from J -> K
    "V":   ("VZBRGITYUPSDNHLXAWMJQOFECK", "Z"),  # Turnover from Z -> A
}

# Reflectors (Umkehrwalzen / UKW) consist of 13 symmetric letter pairs.
# Every mapping is an involution (if A -> Y, then Y -> A) with no fixed points.
HISTORICAL_REFLECTORS: Dict[str, str] = {
    "B": "YRUHQSLDPXNGOKMIEBFZCWVJAT",  # Standard Wehrmacht reflector UKW-B
    "C": "FVPJIAOYEDRZXWGCTKUQSBNMHL",  # Alternative reflector UKW-C
}


def char_to_index(char: str) -> int:
    """Convert an uppercase letter ('A'-'Z') into a 0-based integer (0-25)."""
    char = char.upper()
    if len(char) != 1 or char not in ALPHABET:
        raise ValueError(f"Expected a single letter A-Z, got: {char!r}")
    return ord(char) - ord("A")


def index_to_char(index: int) -> str:
    """Convert a 0-based integer (0-25) back into an uppercase letter."""
    return ALPHABET[index % ALPHABET_SIZE]


class Plugboard:
    """
    Simulates the Enigma Plugboard (Steckerbrett).

    The plugboard sits between the keyboard/lampboard and the entry wheel (ETW).
    Operators connected up to 10 (theoretically up to 13) pairs of letters with
    patch cables. Each cable swaps the two letters symmetrically both before
    entering the rotors and after exiting them.
    """

    def __init__(self, pairs: Optional[Sequence[str]] = None) -> None:
        """
        Initialize the plugboard with a sequence of two-letter swap pairs.

        Args:
            pairs: Sequence of 2-character strings such as ["AB", "CD", "EF"].
                   If None or empty, the plugboard acts as a straight pass-through.
        """
        # Default mapping: identity map (0 -> 0, 1 -> 1, ..., 25 -> 25).
        self.mapping: List[int] = list(range(ALPHABET_SIZE))
        used_letters: Set[str] = set()

        if not pairs:
            return

        if len(pairs) > 13:
            raise ValueError("A plugboard can have at most 13 letter pairs.")

        for pair in pairs:
            cleaned = pair.strip().upper()
            if len(cleaned) != 2 or not cleaned.isalpha():
                raise ValueError(f"Invalid plugboard pair: {pair!r}")

            first, second = cleaned[0], cleaned[1]
            if first == second:
                raise ValueError(f"Cannot connect a letter to itself: {pair!r}")
            if first in used_letters or second in used_letters:
                raise ValueError(
                    f"Letter already connected on plugboard in pair: {pair!r}"
                )

            idx_a = char_to_index(first)
            idx_b = char_to_index(second)

            # Establish bidirectional swap.
            self.mapping[idx_a] = idx_b
            self.mapping[idx_b] = idx_a
            used_letters.update((first, second))

    def swap(self, signal: int) -> int:
        """Pass a signal index (0-25) through the plugboard."""
        return self.mapping[signal]


class Rotor:
    """
    Simulates a single Enigma Rotor (Walze).

    A physical rotor consists of two concentric parts:
        1. Internal Wiring Core: 26 fixed internal wires connecting right-side
           input pins to left-side output contacts.
        2. Alphabet Ring: An outer ring engraved with letters A-Z and cut with
           a turnover notch.

    Because the alphabet ring can be rotated relative to the internal core
    (the Ring Setting / Ringstellung), two independent offsets exist:
        - position (Grundstellung): The letter currently visible in the window.
        - ring_setting (Ringstellung): The offset between the alphabet ring
          and the internal wiring core.

    Crucial Physical Detail:
        The turnover notch is physically cut into the alphabet ring. Therefore,
        turnover always triggers at the same visible window letter (`position`),
        regardless of the `ring_setting`.
    """

    def __init__(
        self,
        name: str,
        wiring: str,
        notches: str,
        position: str = "A",
        ring_setting: str = "A",
    ) -> None:
        """
        Initialize a rotor with its wiring, turnover notch(es), and settings.

        Args:
            name: Identifier of the rotor (e.g., "I", "II", "III").
            wiring: 26-character permutation string for right-to-left encryption.
            notches: One or more letters where this rotor triggers the next rotor.
            position: Initial visible window letter ('A'-'Z').
            ring_setting: Ringstellung letter ('A'-'Z', where 'A'=01, 'Z'=26).
        """
        wiring = wiring.upper()
        if len(wiring) != ALPHABET_SIZE or set(wiring) != set(ALPHABET):
            raise ValueError(f"Rotor {name} wiring must be a 26-letter permutation.")

        self.name: str = name
        self.position: int = char_to_index(position)
        self.ring_setting: int = char_to_index(ring_setting)
        self.notches: Set[int] = {char_to_index(ch) for ch in notches.upper()}

        # Forward map: maps input contact index -> output contact index (R -> L).
        self.forward_map: List[int] = [char_to_index(ch) for ch in wiring]

        # Backward map: exact mathematical inverse of forward_map (L -> R).
        # If forward_map[i] == j, then backward_map[j] == i.
        self.backward_map: List[int] = [0] * ALPHABET_SIZE
        for input_idx, output_idx in enumerate(self.forward_map):
            self.backward_map[output_idx] = input_idx

    @classmethod
    def from_historical(
        cls,
        name: str,
        position: str = "A",
        ring_setting: str = "A",
    ) -> "Rotor":
        """Factory method to construct a historical Enigma I rotor (I through V)."""
        key = name.upper()
        if key not in HISTORICAL_ROTORS:
            valid = ", ".join(HISTORICAL_ROTORS.keys())
            raise ValueError(f"Unknown rotor {name!r}. Choose from: {valid}")
        wiring, notches = HISTORICAL_ROTORS[key]
        return cls(
            name=key,
            wiring=wiring,
            notches=notches,
            position=position,
            ring_setting=ring_setting,
        )

    @property
    def window_letter(self) -> str:
        """Return the letter currently visible in the rotor's window."""
        return index_to_char(self.position)

    def at_notch(self) -> bool:
        """Return True if the rotor is currently aligned with its turnover notch."""
        return self.position in self.notches

    def step(self) -> None:
        """Advance the rotor forward by one position (wrapping Z -> A)."""
        self.position = (self.position + 1) % ALPHABET_SIZE

    def _effective_shift(self) -> int:
        """
        Compute the net angular displacement of the internal wiring core
        relative to the stationary machine housing.

        Geometry check:
            Setting Ringstellung to 'B' (1) aligns letter 'B' on the alphabet
            ring with index 0 on the internal core. Consequently, when 'B' is
            displayed in the window (position=1), the core is back at its
            unrotated reference orientation: (1 - 1) % 26 == 0.
        """
        return (self.position - self.ring_setting) % ALPHABET_SIZE

    def encode_forward(self, signal: int) -> int:
        """
        Route a signal from right to left (towards the reflector).

        Steps:
            1. Shift stationary contact index into the rotated rotor's frame.
            2. Follow the internal forward wire.
            3. Shift back from the rotor's frame into the stationary frame.
        """
        shift = self._effective_shift()
        entry_contact = (signal + shift) % ALPHABET_SIZE
        exit_contact = self.forward_map[entry_contact]
        return (exit_contact - shift) % ALPHABET_SIZE

    def encode_backward(self, signal: int) -> int:
        """
        Route a signal from left to right (returning from the reflector).

        Uses the inverse wiring table with the exact same frame transformation,
        guaranteeing that encode_backward(encode_forward(x)) == x.
        """
        shift = self._effective_shift()
        entry_contact = (signal + shift) % ALPHABET_SIZE
        exit_contact = self.backward_map[entry_contact]
        return (exit_contact - shift) % ALPHABET_SIZE


class Reflector:
    """
    Simulates the stationary Enigma Reflector (Umkehrwalze / UKW).

    The reflector receives the signal from the leftmost rotor, routes it to a
    paired contact, and sends it back through the rotor assembly in reverse.
    """

    def __init__(self, name: str, wiring: str) -> None:
        wiring = wiring.upper()
        if len(wiring) != ALPHABET_SIZE or set(wiring) != set(ALPHABET):
            raise ValueError("Reflector wiring must be a 26-letter permutation.")

        self.name: str = name
        self.mapping: List[int] = [char_to_index(ch) for ch in wiring]

        # Validate physical reflector constraints: symmetric pairs & no self-maps.
        for i, mapped in enumerate(self.mapping):
            if mapped == i:
                raise ValueError(
                    f"Reflector {name} cannot map {index_to_char(i)} to itself."
                )
            if self.mapping[mapped] != i:
                raise ValueError(
                    f"Reflector {name} wiring must be symmetric (involution)."
                )

    @classmethod
    def from_historical(cls, name: str) -> "Reflector":
        """Factory method to construct a historical reflector ('B' or 'C')."""
        key = name.upper()
        if key not in HISTORICAL_REFLECTORS:
            valid = ", ".join(HISTORICAL_REFLECTORS.keys())
            raise ValueError(f"Unknown reflector {name!r}. Choose from: {valid}")
        return cls(name=key, wiring=HISTORICAL_REFLECTORS[key])

    def reflect(self, signal: int) -> int:
        """Reflect a signal index (0-25) to its paired contact."""
        return self.mapping[signal]


@dataclass
class EnigmaConfig:
    """
    Immutable configuration snapshot for initializing or resetting an Enigma.
    Rotors are listed in physical left-to-right order (Slow, Middle, Fast).
    """
    rotors: Tuple[str, str, str] = ("I", "II", "III")
    reflector: str = "B"
    ring_settings: Tuple[str, str, str] = ("A", "A", "A")
    initial_positions: Tuple[str, str, str] = ("A", "A", "A")
    plugboard_pairs: Tuple[str, ...] = ()


class EnigmaMachine:
    """
    Complete 3-rotor Enigma I machine combining plugboard, rotors, and reflector.
    """

    def __init__(self, config: EnigmaConfig) -> None:
        """Construct an Enigma machine from an EnigmaConfig object."""
        # Validate that no physical rotor is installed in two slots at once.
        if len(set(config.rotors)) != 3:
            raise ValueError("All three installed rotors must be distinct.")

        # Assemble rotors in physical Left -> Middle -> Right order.
        self.left_rotor = Rotor.from_historical(
            name=config.rotors[0],
            position=config.initial_positions[0],
            ring_setting=config.ring_settings[0],
        )
        self.middle_rotor = Rotor.from_historical(
            name=config.rotors[1],
            position=config.initial_positions[1],
            ring_setting=config.ring_settings[1],
        )
        self.right_rotor = Rotor.from_historical(
            name=config.rotors[2],
            position=config.initial_positions[2],
            ring_setting=config.ring_settings[2],
        )

        self.reflector = Reflector.from_historical(config.reflector)
        self.plugboard = Plugboard(config.plugboard_pairs)

    @property
    def rotor_positions(self) -> str:
        """Return the current 3-letter window display (Left, Middle, Right)."""
        return (
            self.left_rotor.window_letter
            + self.middle_rotor.window_letter
            + self.right_rotor.window_letter
        )

    def set_positions(self, positions: str) -> None:
        """Manually rotate the three rotors to a given 3-letter window string."""
        positions = positions.upper()
        if len(positions) != 3 or not positions.isalpha():
            raise ValueError("Positions must be a 3-letter string (e.g., 'AAA').")
        self.left_rotor.position = char_to_index(positions[0])
        self.middle_rotor.position = char_to_index(positions[1])
        self.right_rotor.position = char_to_index(positions[2])

    def _step_rotors(self) -> None:
        """
        Advance the rotors according to the Enigma mechanical pawl mechanism.

        Double-Stepping Anomaly Explained:
            Unlike a simple car odometer, Enigma uses three pawls pushed forward
            on every keypress:
              - The rightmost pawl always engages and steps the right rotor.
              - The middle pawl can engage only when the right rotor is at its
                notch.
              - The left pawl can engage only when the middle rotor is at its
                notch. Because the left pawl rests against the notch of the
                middle rotor while pushing the left rotor's ratchet, it pushes
                BOTH the left rotor AND the middle rotor simultaneously!

            Example with Rotors I (Q), II (E), III (V) starting at "ADU":
              Keypress 1: Right steps normally               -> "ADV"
              Keypress 2: Right is at 'V', so Middle & Right -> "AEW"
              Keypress 3: Middle is at 'E', so ALL THREE     -> "BFX" (double step!)
              Keypress 4: Right steps normally               -> "BFY"
        """
        middle_at_notch = self.middle_rotor.at_notch()
        right_at_notch = self.right_rotor.at_notch()

        # Check middle rotor notch FIRST: triggers both left and middle rotors.
        if middle_at_notch:
            self.left_rotor.step()
            self.middle_rotor.step()
        elif right_at_notch:
            # Otherwise, right rotor notch advances the middle rotor.
            self.middle_rotor.step()

        # The rightmost (fast) rotor ALWAYS advances on every keypress.
        self.right_rotor.step()

    def encrypt_char(self, char: str, trace: bool = False) -> str:
        """
        Encrypt (or decrypt) a single alphabetic character A-Z.

        Args:
            char: Single letter to process.
            trace: If True, print the complete electrical signal path.

        Returns:
            The resulting encrypted/decrypted uppercase letter.
        """
        # Step 1: Mechanical rotation occurs BEFORE electrical contact closes.
        self._step_rotors()

        signal = char_to_index(char)
        steps_log: List[str] = [f"In:{index_to_char(signal)}"]

        # Step 2: Entry through the Plugboard.
        signal = self.plugboard.swap(signal)
        steps_log.append(f"PB:{index_to_char(signal)}")

        # Step 3: Forward pass through rotors (Right -> Middle -> Left).
        signal = self.right_rotor.encode_forward(signal)
        steps_log.append(f"R({self.right_rotor.name}):{index_to_char(signal)}")

        signal = self.middle_rotor.encode_forward(signal)
        steps_log.append(f"M({self.middle_rotor.name}):{index_to_char(signal)}")

        signal = self.left_rotor.encode_forward(signal)
        steps_log.append(f"L({self.left_rotor.name}):{index_to_char(signal)}")

        # Step 4: Reflection through the UKW.
        signal = self.reflector.reflect(signal)
        steps_log.append(f"UKW-{self.reflector.name}:{index_to_char(signal)}")

        # Step 5: Backward pass through rotors (Left -> Middle -> Right).
        signal = self.left_rotor.encode_backward(signal)
        steps_log.append(f"L^-1:{index_to_char(signal)}")

        signal = self.middle_rotor.encode_backward(signal)
        steps_log.append(f"M^-1:{index_to_char(signal)}")

        signal = self.right_rotor.encode_backward(signal)
        steps_log.append(f"R^-1:{index_to_char(signal)}")

        # Step 6: Exit through the Plugboard to the Lampboard.
        signal = self.plugboard.swap(signal)
        output_char = index_to_char(signal)
        steps_log.append(f"Out:{output_char}")

        if trace:
            print(f"[{self.rotor_positions}] " + " -> ".join(steps_log))

        return output_char

    def process_message(
        self,
        text: str,
        preserve_non_alpha: bool = False,
        group_size: int = 0,
        trace: bool = False,
    ) -> str:
        """
        Encrypt or decrypt an entire string message.

        Args:
            text: Input plaintext or ciphertext.
            preserve_non_alpha: If True, keep spaces/punctuation untouched
                                without stepping rotors. If False (historical
                                behavior), strip all non-alphabetic characters.
            group_size: If > 0 (e.g., 5 for traditional radio telegram blocks)
                        and preserve_non_alpha is False, format output into
                        space-separated groups of this length.
            trace: If True, print step-by-step signal tracing for each letter.

        Returns:
            Processed ciphertext or plaintext string.
        """
        result_chars: List[str] = []

        for ch in text.upper():
            if ch in ALPHABET:
                result_chars.append(self.encrypt_char(ch, trace=trace))
            elif preserve_non_alpha:
                result_chars.append(ch)

        output = "".join(result_chars)

        if group_size > 0 and not preserve_non_alpha:
            return " ".join(
                output[i : i + group_size] for i in range(0, len(output), group_size)
            )

        return output


# =============================================================================
# Verification & Demonstration
# =============================================================================
if __name__ == "__main__":
    print("=== 1. Historical Test Vector Verification ===")
    # Known reference test vector:
    # Rotors: I-II-III, Reflector: B, Rings: AAA, Positions: AAA, No Plugboard
    # Plaintext "AAAAA" MUST encrypt to "BDZGO".
    ref_config = EnigmaConfig(
        rotors=("I", "II", "III"),
        reflector="B",
        ring_settings=("A", "A", "A"),
        initial_positions=("A", "A", "A"),
    )
    ref_enigma = EnigmaMachine(ref_config)
    test_cipher = ref_enigma.process_message("AAAAA", trace=True)
    assert test_cipher == "BDZGO", f"Expected BDZGO, got {test_cipher}"
    print(f"Verified: AAAAA -> {test_cipher} (matches historical Enigma I)\n")

    print("=== 2. Double-Stepping Anomaly Verification ===")
    # Starting at "ADU" with Rotors I(Q)-II(E)-III(V) must step through:
    # ADV -> AEW -> BFX -> BFY
    ds_config = EnigmaConfig(
        rotors=("I", "II", "III"),
        reflector="B",
        initial_positions=("A", "D", "U"),
    )
    ds_enigma = EnigmaMachine(ds_config)
    observed_positions: List[str] = []
    for _ in range(4):
        ds_enigma.encrypt_char("A")
        observed_positions.append(ds_enigma.rotor_positions)
    print("Observed rotor sequence from ADU:", " -> ".join(observed_positions))
    assert observed_positions == ["ADV", "AEW", "BFX", "BFY"]
    print("Double-stepping anomaly verified!\n")

    print("=== 3. Full Encryption & Decryption Demo ===")
    daily_key = EnigmaConfig(
        rotors=("III", "I", "V"),
        reflector="B",
        ring_settings=("B", "M", "K"),
        initial_positions=("Q", "E", "V"),
        plugboard_pairs=("AB", "CD", "EF", "GH", "IJ", "KL", "MN"),
    )

    plaintext = "HELLO WORLD"

    # Encrypt using the sender's machine
    sender_machine = EnigmaMachine(daily_key)
    ciphertext = sender_machine.process_message(plaintext, group_size=5)

    # Decrypt using an identically configured receiver's machine
    receiver_machine = EnigmaMachine(daily_key)
    decrypted = receiver_machine.process_message(ciphertext)

    print(f"Plaintext : {plaintext}")
    print(f"Ciphertext: {ciphertext}")
    print(f"Decrypted : {decrypted}")
    assert decrypted == plaintext.replace(" ", "")
