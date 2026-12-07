"""
Enigma I（ドイツ国防軍 / 空軍仕様）暗号機シミュレータ
=========================================================

このモジュールは、第二次世界大戦中に使用された3ローター式電気機械式暗号機
「Enigma I」の動作を歴史的仕様に基づき正確に再現するシミュレータです。

各キー入力時の電気信号の流れ:
    1. 機械的ステッピング（回転）:
       電気信号が流れる前に、爪とラチェット機構（ダブルステッピング現象を含む）
       に従ってローターが1ステップ回転します。
    2. 往路パス（右 -> 左）:
       キーボード -> プラグボード -> 右ローター -> 中央ローター -> 左ローター
    3. リフレクタによる折り返し:
       左ローター -> リフレクタ（UKW）
    4. 復路パス（左 -> 右）:
       リフレクタ -> 左ローター（逆方向） -> 中央ローター（逆方向）
       -> 右ローター（逆方向） -> プラグボード -> ランプボード

暗号学的な主な特徴:
    - 可逆性（対合 / Involution）: リフレクタを境に電気回路が対称であるため、
      暗号文の復号には暗号化時と全く同じ機械設定（ローター構成、リング設定、
      初期位置、プラグボード配線）をそのまま使用できます。
    - 自己暗号化の不在: リフレクタが必ず入力とは別の配線へ信号を折り返す構造上、
      ある文字がそれ自身と同じ文字に暗号化されることは決してありません。
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

# 標準の26文字大文字アルファベット（A=0 .. Z=25）
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALPHABET_SIZE = len(ALPHABET)


# =============================================================================
# 歴史的な Enigma I / M3 ハードウェア仕様
# =============================================================================
# 各ローター仕様は、標準アルファベット A..Z に対応する内部配線の置換文字列と、
# 次のローターを繰り上げる切り欠き（ノッチ）位置の文字のペアで定義されます。
# ローターの窓に表示されている文字がノッチ位置にある状態で次のキーを押すと、
# 左隣のローターが1ステップ回転します。
HISTORICAL_ROTORS: Dict[str, Tuple[str, str]] = {
    "I":   ("EKMFLGDQVZNTOWYHXUSPAIBRCJ", "Q"),  # Q -> R への回転時に繰り上げ
    "II":  ("AJDKSIRUXBLHWTMCQGZNPYFVOE", "E"),  # E -> F への回転時に繰り上げ
    "III": ("BDFHJLCPRTXVZNYEIWGAKMUSQO", "V"),  # V -> W への回転時に繰り上げ
    "IV":  ("ESOVPZJAYQUIRHXLNFTGKDCMWB", "J"),  # J -> K への回転時に繰り上げ
    "V":   ("VZBRGITYUPSDNHLXAWMJQOFECK", "Z"),  # Z -> A への回転時に繰り上げ
}

# リフレクタ（反転ローター / Umkehrwalzen / UKW）は13組の対称な文字ペアで構成されます。
# すべてのマッピングは対合（A -> Y ならば Y -> A）であり、不動点（自己マッピング）を持ちません。
HISTORICAL_REFLECTORS: Dict[str, str] = {
    "B": "YRUHQSLDPXNGOKMIEBFZCWVJAT",  # ドイツ国防軍標準リフレクタ UKW-B
    "C": "FVPJIAOYEDRZXWGCTKUQSBNMHL",  # 代替リフレクタ UKW-C
}


def char_to_index(char: str) -> int:
    """大文字アルファベット（'A'-'Z'）を0始まりの整数（0-25）に変換します。"""
    char = char.upper()
    if len(char) != 1 or char not in ALPHABET:
        raise ValueError(f"Expected a single letter A-Z, got: {char!r}")
    return ord(char) - ord("A")


def index_to_char(index: int) -> str:
    """0始まりの整数（0-25）を大文字アルファベットに戻します。"""
    return ALPHABET[index % ALPHABET_SIZE]


class Plugboard:
    """
    エニグマのプラグボード（Steckerbrett）をシミュレートするクラス。

    プラグボードはキーボード／ランプボードと入力ホイール（ETW）の間に位置します。
    通信士はパッチケーブルを使って最大10組（理論上は最大13組）の文字ペアを接続しました。
    各ケーブルは、ローターに入る前と出た後の両方で2つの文字を対称的に入れ替えます。
    """

    def __init__(self, pairs: Optional[Sequence[str]] = None) -> None:
        """
        2文字の交換ペアのシーケンスを指定してプラグボードを初期化します。

        Args:
            pairs: ["AB", "CD", "EF"] のような2文字の文字列のシーケンス。
                   None または空の場合、プラグボードは変換なしの素通りとして機能します。
        """
        # デフォルトのマッピング: 恒等写像（0 -> 0, 1 -> 1, ..., 25 -> 25）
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

            # 双方向の文字入れ替えを設定
            self.mapping[idx_a] = idx_b
            self.mapping[idx_b] = idx_a
            used_letters.update((first, second))

    def swap(self, signal: int) -> int:
        """信号インデックス（0-25）をプラグボードに通して変換します。"""
        return self.mapping[signal]


class Rotor:
    """
    単一のエニグマ・ローター（Walze）をシミュレートするクラス。

    物理的なローターは同心円状の2つの部品で構成されています:
        1. 内部配線コア: 右側の入力ピンと左側の出力接点を結ぶ26本の固定内部配線。
        2. アルファベットリング: 外周に A-Z の文字が刻印され、繰り上げ用ノッチが
           刻まれた外輪リング。

    アルファベットリングは内部コアに対して回転させて固定できるため
    （リング設定 / Ringstellung）、2つの独立したオフセットが存在します:
        - position（Grundstellung）: 小窓に現在表示されている文字。
        - ring_setting（Ringstellung）: アルファベットリングと内部配線コアのずれ。

    重要な物理的仕様:
        繰り上げ用ノッチはアルファベットリング側に物理的に刻まれています。そのため、
        `ring_setting` の値にかかわらず、繰り上げは常に小窓に表示される同じ文字
        （`position`）のタイミングで発生します。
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
        配線、繰り上げノッチ、初期位置、リング設定を指定してローターを初期化します。

        Args:
            name: ローターの識別名（例: "I", "II", "III"）。
            wiring: 右から左への暗号化に対応する26文字の置換文字列。
            notches: 次のローターを回転させるトリガーとなる1文字以上の文字列。
            position: 初期状態で小窓に表示される文字（'A'-'Z'）。
            ring_setting: リング設定文字（'A'-'Z'、'A'=01, 'Z'=26 に対応）。
        """
        wiring = wiring.upper()
        if len(wiring) != ALPHABET_SIZE or set(wiring) != set(ALPHABET):
            raise ValueError(f"Rotor {name} wiring must be a 26-letter permutation.")

        self.name: str = name
        self.position: int = char_to_index(position)
        self.ring_setting: int = char_to_index(ring_setting)
        self.notches: Set[int] = {char_to_index(ch) for ch in notches.upper()}

        # 往路マップ: 入力接点インデックス -> 出力接点インデックス（右 -> 左）
        self.forward_map: List[int] = [char_to_index(ch) for ch in wiring]

        # 復路マップ: forward_map の厳密な逆写像（左 -> 右）
        # forward_map[i] == j ならば backward_map[j] == i となる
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
        """歴史的な Enigma I ローター（I〜V）を生成するファクトリメソッド。"""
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
        """ローターの小窓に現在表示されている文字を返します。"""
        return index_to_char(self.position)

    def at_notch(self) -> bool:
        """ローターが現在繰り上げノッチの位置にある場合 True を返します。"""
        return self.position in self.notches

    def step(self) -> None:
        """ローターを1ステップ前進させます（Z -> A へ循環）。"""
        self.position = (self.position + 1) % ALPHABET_SIZE

    def _effective_shift(self) -> int:
        """
        固定された筐体に対する、内部配線コアの正味の回転角（オフセット）を計算します。

        幾何学的検証:
            Ringstellung を 'B' (1) に設定すると、アルファベットリング上の 'B' が
            内部コアのインデックス 0 と一致します。その結果、小窓に 'B' が表示された
            状態（position=1）では、内部コアは回転なしの基準位置に戻ります:
            (1 - 1) % 26 == 0
        """
        return (self.position - self.ring_setting) % ALPHABET_SIZE

    def encode_forward(self, signal: int) -> int:
        """
        信号を右から左（リフレクタ方向）へ通します。

        処理手順:
            1. 固定接点インデックスを回転したローターの座標系へシフト。
            2. 内部の往路配線に沿って変換。
            3. ローターの座標系から固定筐体の座標系へ逆シフト。
        """
        shift = self._effective_shift()
        entry_contact = (signal + shift) % ALPHABET_SIZE
        exit_contact = self.forward_map[entry_contact]
        return (exit_contact - shift) % ALPHABET_SIZE

    def encode_backward(self, signal: int) -> int:
        """
        信号を左から右（リフレクタからの戻り方向）へ通します。

        往路と全く同じ座標変換を逆配線テーブルに適用することで、
        encode_backward(encode_forward(x)) == x を保証します。
        """
        shift = self._effective_shift()
        entry_contact = (signal + shift) % ALPHABET_SIZE
        exit_contact = self.backward_map[entry_contact]
        return (exit_contact - shift) % ALPHABET_SIZE


class Reflector:
    """
    固定されたエニグマ・リフレクタ（Umkehrwalze / UKW）をシミュレートするクラス。

    リフレクタは最左端のローターから信号を受け取り、対になる接点へルーティングして、
    ローター群へ逆方向に送り返します。
    """

    def __init__(self, name: str, wiring: str) -> None:
        wiring = wiring.upper()
        if len(wiring) != ALPHABET_SIZE or set(wiring) != set(ALPHABET):
            raise ValueError("Reflector wiring must be a 26-letter permutation.")

        self.name: str = name
        self.mapping: List[int] = [char_to_index(ch) for ch in wiring]

        # リフレクタの物理的制約（対称ペアであること、自己マッピングがないこと）を検証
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
        """歴史的なリフレクタ（'B' または 'C'）を生成するファクトリメソッド。"""
        key = name.upper()
        if key not in HISTORICAL_REFLECTORS:
            valid = ", ".join(HISTORICAL_REFLECTORS.keys())
            raise ValueError(f"Unknown reflector {name!r}. Choose from: {valid}")
        return cls(name=key, wiring=HISTORICAL_REFLECTORS[key])

    def reflect(self, signal: int) -> int:
        """信号インデックス（0-25）を対になる接点へ折り返します。"""
        return self.mapping[signal]


@dataclass
class EnigmaConfig:
    """
    エニグマ機の初期化・リセット用の不変設定スナップショット。
    ローターは物理的な左から右の順（低速, 中速, 高速）で指定します。
    """
    rotors: Tuple[str, str, str] = ("I", "II", "III")
    reflector: str = "B"
    ring_settings: Tuple[str, str, str] = ("A", "A", "A")
    initial_positions: Tuple[str, str, str] = ("A", "A", "A")
    plugboard_pairs: Tuple[str, ...] = ()


class EnigmaMachine:
    """
    プラグボード、ローター3枚、リフレクタを統合した完全な Enigma I 暗号機クラス。
    """

    def __init__(self, config: EnigmaConfig) -> None:
        """EnigmaConfig オブジェクトからエニグマ機を構築します。"""
        # 同じ物理ローターが複数のスロットに重複セットされていないか検証
        if len(set(config.rotors)) != 3:
            raise ValueError("All three installed rotors must be distinct.")

        # 物理的な 左 -> 中央 -> 右 の順序でローターを組み立て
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
        """現在の小窓の3文字表示（左, 中央, 右）を返します。"""
        return (
            self.left_rotor.window_letter
            + self.middle_rotor.window_letter
            + self.right_rotor.window_letter
        )

    def set_positions(self, positions: str) -> None:
        """3つのローターを指定された3文字の小窓位置へ手動で回転させます。"""
        positions = positions.upper()
        if len(positions) != 3 or not positions.isalpha():
            raise ValueError("Positions must be a 3-letter string (e.g., 'AAA').")
        self.left_rotor.position = char_to_index(positions[0])
        self.middle_rotor.position = char_to_index(positions[1])
        self.right_rotor.position = char_to_index(positions[2])

    def _step_rotors(self) -> None:
        """
        エニグマの機械式爪機構に従ってローターを前進させます。

        ダブルステッピング現象（Double-Stepping Anomaly）の仕組み:
            一般的な自動車のオドメーター（積算計）とは異なり、エニグマはキーを押すたびに
            3本の送り爪が同時に前へ押し出される構造になっています:
              - 右端の爪は常に噛み合い、毎回右ローターを1ステップ進めます。
              - 中央の爪は、右ローターがノッチ位置にあるときのみ噛み合います。
              - 左の爪は、中央ローターがノッチ位置にあるときのみ噛み合います。
                このとき、左の爪は中央ローターのノッチに落ち込んで左ローターのラチェットを
                押すため、左ローターと中央ローターの両方を同時に1ステップ押し進めます。

            ローター I (Q), II (E), III (V) を初期位置 "ADU" から動かした場合の例:
              1打鍵目: 右ローターのみ通常回転                 -> "ADV"
              2打鍵目: 右が 'V' のため中央と右が回転         -> "AEW"
              3打鍵目: 中央が 'E' のため3枚すべてが回転      -> "BFX"（ダブルステップ発生！）
              4打鍵目: 右ローターのみ通常回転                 -> "BFY"
        """
        middle_at_notch = self.middle_rotor.at_notch()
        right_at_notch = self.right_rotor.at_notch()

        # 中央ローターのノッチを先に判定: 左と中央の両ローターを同時に進める
        if middle_at_notch:
            self.left_rotor.step()
            self.middle_rotor.step()
        elif right_at_notch:
            # それ以外で右ローターがノッチにある場合、中央ローターを進める
            self.middle_rotor.step()

        # 最右端（高速）ローターは打鍵ごとに必ず1ステップ進む
        self.right_rotor.step()

    def encrypt_char(self, char: str, trace: bool = False) -> str:
        """
        アルファベット1文字（A-Z）を暗号化（または復号）します。

        Args:
            char: 処理する1文字。
            trace: True の場合、電気信号の全通過経路を標準出力に表示します。

        Returns:
            変換後の大文字アルファベット1文字。
        """
        # ステップ 1: 電気接点が閉じる「前」に機械的回転が発生する
        self._step_rotors()

        signal = char_to_index(char)
        steps_log: List[str] = [f"In:{index_to_char(signal)}"]

        # ステップ 2: 往路のプラグボード通過
        signal = self.plugboard.swap(signal)
        steps_log.append(f"PB:{index_to_char(signal)}")

        # ステップ 3: ローター群の往路通過（右 -> 中央 -> 左）
        signal = self.right_rotor.encode_forward(signal)
        steps_log.append(f"R({self.right_rotor.name}):{index_to_char(signal)}")

        signal = self.middle_rotor.encode_forward(signal)
        steps_log.append(f"M({self.middle_rotor.name}):{index_to_char(signal)}")

        signal = self.left_rotor.encode_forward(signal)
        steps_log.append(f"L({self.left_rotor.name}):{index_to_char(signal)}")

        # ステップ 4: リフレクタ（UKW）による折り返し
        signal = self.reflector.reflect(signal)
        steps_log.append(f"UKW-{self.reflector.name}:{index_to_char(signal)}")

        # ステップ 5: ローター群の復路通過（左 -> 中央 -> 右）
        signal = self.left_rotor.encode_backward(signal)
        steps_log.append(f"L^-1:{index_to_char(signal)}")

        signal = self.middle_rotor.encode_backward(signal)
        steps_log.append(f"M^-1:{index_to_char(signal)}")

        signal = self.right_rotor.encode_backward(signal)
        steps_log.append(f"R^-1:{index_to_char(signal)}")

        # ステップ 6: 復路のプラグボードを通過しランプボードへ出力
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
        文字列メッセージ全体を暗号化または復号します。

        Args:
            text: 入力する平文または暗号文。
            preserve_non_alpha: True の場合、ローターを進めずに空白や記号をそのまま保持します。
                                False の場合（歴史的運用仕様）、アルファベット以外の文字を除去します。
            group_size: 0 より大きい値（伝統的な無線電報形式なら 5）かつ preserve_non_alpha が
                        False の場合、指定文字数ごとにスペース区切りで整形します。
            trace: True の場合、1文字ごとの信号トレースを出力します。

        Returns:
            処理後の暗号文または平文文字列。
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
# 動作検証とデモンストレーション
# =============================================================================
if __name__ == "__main__":
    print("=== 1. Historical Test Vector Verification ===")
    # 既知の基準テストベクタ:
    # ローター: I-II-III, リフレクタ: B, リング設定: AAA, 初期位置: AAA, プラグボードなし
    # 平文 "AAAAA" は必ず "BDZGO" に暗号化されなければならない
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
    # ローター I(Q)-II(E)-III(V) を "ADU" から開始した場合の遷移:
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

    # 送信側の設定で暗号化
    sender_machine = EnigmaMachine(daily_key)
    ciphertext = sender_machine.process_message(plaintext, group_size=5)

    # 同一設定の受信側マシンで復号
    receiver_machine = EnigmaMachine(daily_key)
    decrypted = receiver_machine.process_message(ciphertext)

    print(f"Plaintext : {plaintext}")
    print(f"Ciphertext: {ciphertext}")
    print(f"Decrypted : {decrypted}")
    assert decrypted == plaintext.replace(" ", "")