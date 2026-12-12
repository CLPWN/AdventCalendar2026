# Pythonで理解するファジング入門：Blackbox から Greybox ファザーを自作してみた


## 1. はじめに

ソフトウェアのテスト手法のひとつに「ファジング（Fuzzing）」があります。セキュリティ分野やOSSの開発現場では定番ですが、初めて触れると「環境構築が大変そう」「大きなマシンで何時間も回すもの」という印象を持つかもしれません。

この記事では、ファジングの基本を整理したあと、Pythonの標準ライブラリだけで動く最小限のファザー（ファジングを行うプログラム）を自作します。完全ランダムな入力を投げる手法（Blackbox）と、コードの通過範囲を利用する手法（Greybox）でどれくらい差が出るのか、実測値で比べていきます。さらに後半では、自作したファザーを少し拡張し、クラッシュしない Web アプリケーションの脆弱性（パストラバーサル）を自動で見つけるところまで試します。

この記事で紹介するコード一式（ステップごとの実装や比較スクリプトを含む）は、以下の GitHub リポジトリで公開しています。

https://github.com/kr37577/CLPWN_AdventCalendar2026_Fuzzing

## 2. ファジングとは何か

### 起源と定義

ファジングのきっかけとなったのは、1990年にウィスコンシン大学の Barton P. Miller らが発表した論文です。ランダムな文字列を生成するプログラムを「fuzz」と名付け、UNIXの標準ユーティリティに流し込んだところ、およそ24%以上のプログラムがクラッシュなどを引き起こしました（Miller et al., 1990）。この実験を起点として、現在のファジングという手法が広がっています。

近年のサーベイ論文（Manès et al., 2021）では、対象プログラムが想定する範囲からはみ出す入力を繰り返し実行することを「Fuzzing」と定義しています。さらに、それによってクラッシュなどの正しさの基準への違反を検出する行為を「Fuzz Testing」として区別しています。普段の開発現場や記事では両者をまとめてファジングと呼ぶことも多く、この記事でも以降はその慣例にならいます。

### 3つの分類

対象プログラムの内部構造をどこまで利用するかによって、ファジングは大きく3つに分かれます（Manès et al., 2021）。

| 分類 | 内部構造の利用 | 特徴 |
| ----- | ----- | ----- |
| Blackbox（ブラックボックス） | 利用しない | 中身を見ず、ランダムまたは仕様に沿って入力を作る。実装は単純だが、深い条件分岐には届きにくい。 |
| Greybox（グレーボックス） | 一部利用する | 実行時にカバレッジ（どの行や分岐を通ったか）などの軽い情報を集め、新しい経路を通った入力をベースに変異させる。実務で使われるツールの主流。 |
| Whitebox（ホワイトボックス） | 完全に利用する | ソースコードやバイナリを解析し、分岐条件を数式（制約）として取り出してソルバーで解く。特定の経路を通る入力を直接計算できるが、計算コストが重い。 |

今回はまず Blackbox ファザーで限界を確かめ、そのあとで主流の Greybox ファザーを自作します。実装の構成は、ファジングの定番教科書である『The Fuzzing Book』（Andreas Zeller et al.）を参考にしました。

## 3. 検証対象と Blackbox ファザーの限界

### 検証用のターゲット関数

差がはっきり見えるように、先頭5文字が `"clpwn"` のときだけ例外を投げる関数 `target(s)` を用意します。実世界のC/C++プログラムではセグメンテーション違反などがクラッシュにあたりますが、ここではPythonの未処理例外をクラッシュに見立てています。

```python
def target(s: str) -> None:
    if len(s) > 0 and s[0] == "c":
        if len(s) > 1 and s[1] == "l":
            if len(s) > 2 and s[2] == "p":
                if len(s) > 3 and s[3] == "w":
                    if len(s) > 4 and s[4] == "n":
                        raise ValueError("Crash found!")
```

### Blackbox ファザーの実装と実行結果

Blackbox ファザーにも元となる入力（シード）を変異させる方式はありますが、ここでは比較のベースラインとして、最も素朴な「毎回ゼロからランダム文字列を生成する方式」を使います。印字可能なASCII文字（95種類）から長さ0〜10文字の文字列を作り、`target()` に最大100,000回渡します。

```python
import random
import string
import time

PRINTABLE_CHARS = string.printable[:95]

def blackbox_fuzz(max_trials: int = 100_000) -> None:
    start = time.perf_counter()
    for trial in range(1, max_trials + 1):
        length = random.randint(0, 10)
        s = "".join(random.choice(PRINTABLE_CHARS) for _ in range(length))
        try:
            target(s)
        except ValueError as e:
            elapsed = time.perf_counter() - start
            print(f"[Crash!] {trial}回目 ({elapsed:.3f}秒) 入力={s!r} エラー={e}")
            return
    print(f"[終了] {max_trials}回試しましたがクラッシュは見つかりませんでした ({time.perf_counter() - start:.3f}秒)")
```

先ほどの `target()` とあわせて `blackbox_fuzz()` を実行した結果は以下のとおりです（環境：Python 3.12.16 / Linux）。

```text
[終了] 100000回試しましたがクラッシュは見つかりませんでした (0.217秒)
```

長さ5文字以上の文字列が生成された場合でも、95種類の文字から先頭5文字を偶然すべて当てる確率は次のとおりです。

$$
\frac{1}{95^5} = \frac{1}{7,737,809,375}
$$

約77億分の1（長さ0〜4文字が選ばれる分も含めるとさらに低くなります）。10万回の試行ではまず届きません。

## 4. 最小限で作る Greybox ファザー

Blackbox ファザーがうまくいかない理由は単純で、「1文字目が `"c"` だった」という途中までの正解を毎回捨てているからです。Greybox ファザーは一般的に3つの要素で成り立ちます。それぞれの役割と、今回の実装での作り方は次のとおりです。

| 要素 | 一般的な役割 | 今回の実装 |
| ----- | ----- | ----- |
| ミューテーター（Mutator） | 既存の入力を少しずつ書き換えて新しい入力を作る | 1文字の削除・挿入・置換のいずれかをランダムに適用する（`mutate()`） |
| カバレッジ計測器 | 実行時にプログラムのどこを通過したかを記録する | Python標準の `sys.settrace()` で `target()` 内の通過行番号を記録する（`run_with_coverage()`） |
| コーパス（Corpus）管理 | 新しい経路を通った入力（シード）を保存し、次の材料にする | まだ通っていない行を踏んだ入力をリストに追加し、ランダムに選んで再利用する（`greybox_fuzz()`） |

### カバレッジ計測の動作確認

後述の `fuzzer.py` に含まれる `run_with_coverage()` を使って `target()` の通過行を記録すると、正解に1文字近づくたびに行番号（`fuzzer.py` の11〜16行目）が1つずつ増えています。

```text
  入力=''      -> 通過した行=[11] / 例外=None
  入力='x'     -> 通過した行=[11] / 例外=None
  入力='c'     -> 通過した行=[11, 12] / 例外=None
  入力='cl'    -> 通過した行=[11, 12, 13] / 例外=None
  入力='clp'   -> 通過した行=[11, 12, 13, 14] / 例外=None
  入力='clpw'  -> 通過した行=[11, 12, 13, 14, 15] / 例外=None
  入力='clpwn' -> 通過した行=[11, 12, 13, 14, 15, 16] / 例外=ValueError('Crash found!')
```

### Greybox ファザーの実装

3つの仕組みを1ファイル（約80行）にまとめたものが `fuzzer.py` です。外部ライブラリは使っていません。

```python
import random
import string
import sys
import time

PRINTABLE_CHARS = string.printable[:95]


# 1. 検証用ターゲット関数
def target(s: str) -> None:
    if len(s) > 0 and s[0] == "c":
        if len(s) > 1 and s[1] == "l":
            if len(s) > 2 and s[2] == "p":
                if len(s) > 3 and s[3] == "w":
                    if len(s) > 4 and s[4] == "n":
                        raise ValueError("Crash found!")


# 2. ミューテーター（削除・挿入・置換のいずれかをランダム適用）
def mutate(s: str) -> str:
    op = random.choice(["delete", "insert", "replace"])
    if op == "delete" and s:
        pos = random.randint(0, len(s) - 1)
        return s[:pos] + s[pos + 1 :]
    if op == "replace" and s:
        pos = random.randint(0, len(s) - 1)
        return s[:pos] + random.choice(PRINTABLE_CHARS) + s[pos + 1 :]
    # 挿入（空文字で delete/replace が選ばれた場合のフォールバックも兼ねる）
    pos = random.randint(0, len(s))
    return s[:pos] + random.choice(PRINTABLE_CHARS) + s[pos:]


# 3. カバレッジ計測器（sys.settrace でターゲット関数内の通過行番号を記録）
def run_with_coverage(func, arg: str) -> tuple[set[int], Exception | None]:
    covered: set[int] = set()
    target_name = func.__name__

    def trace_lines(frame, event, _arg):
        if event == "line" and frame.f_code.co_name == target_name:
            covered.add(frame.f_lineno)
        return trace_lines

    error = None
    sys.settrace(trace_lines)
    try:
        func(arg)
    except Exception as e:
        error = e
    finally:
        # 例外発生時も必ずトレースを解除する
        sys.settrace(None)
    return covered, error


# 4. Greybox ファジングループ（コーパス管理）
def greybox_fuzz(max_trials: int = 100_000) -> None:
    corpus = [""]
    seen_lines: set[int] = set()
    start = time.perf_counter()

    for trial in range(1, max_trials + 1):
        candidate = mutate(random.choice(corpus))
        covered, error = run_with_coverage(target, candidate)

        if error is not None:
            elapsed = time.perf_counter() - start
            print(f"[Crash!] {trial}回目 ({elapsed:.3f}秒) 入力={candidate!r} エラー={error}")
            return

        new_lines = covered - seen_lines
        if new_lines:
            seen_lines.update(new_lines)
            corpus.append(candidate)
            print(f"[新カバレッジ] {trial:5}回目: 行={sorted(new_lines)} シード追加={candidate!r}")

    print(f"[終了] {max_trials}回でクラッシュ未発見 ({time.perf_counter() - start:.3f}秒)")


if __name__ == "__main__":
    greybox_fuzz()
```

### 実行結果

`fuzzer.py` を動かしたときの出力です。28,968回目、0.358秒でクラッシュに到達しました。

```text
[新カバレッジ]     1回目: 行=[11] シード追加='K'
[新カバレッジ]   348回目: 行=[12] シード追加='c'
[新カバレッジ]   571回目: 行=[13] シード追加='cl'
[新カバレッジ] 18861回目: 行=[14] シード追加='clp'
[新カバレッジ] 21187回目: 行=[15] シード追加='clpw'
[Crash!] 28968回目 (0.358秒) 入力='clpwn' エラー=Crash found!
```

1回目に `'K'` がシードに入っているのは、最初の実行で `target()` の先頭行（11行目）を初めて通ったためです。そのあとは `'c'` → `'cl'` → `'clp'` → `'clpw'` → `'clpwn'` と、1文字ずつ条件を突破しています。

## 5. Blackbox と Greybox の比較

再現性を確かめるため、上限100,000回の試行をそれぞれ5回ずつ回して比べました。

| 方式 | 成功率（5回中） | 平均試行回数 | 平均実行時間 |
| ----- | ----- | ----- | ----- |
| Blackbox（完全ランダム生成） | 0 / 5 | 100,000.0 回（上限打ち切り） | 0.212 秒（未発見・打ち切り） |
| Greybox（変異＋カバレッジ誘導） | 5 / 5 | 41,108.4 回 | 0.728 秒（発見まで） |

Blackbox は5回とも見つからず上限の100,000回で打ち切られました。私の環境では100,000回あたり約0.212秒（秒速約47万回）のペースなので、期待値どおり77億回試すと約4.5時間、長さ0〜4文字のハズレも含めると約8.4時間かかる計算になります。

一方の Greybox は、`sys.settrace()` のオーバーヘッドにより1回あたりの実行コストは重くなります。それでも、5文字を同時に当てる探索（$95^5 \approx 77\text{億}$ 通り）を1文字ずつの段階的な探索（基本は $95 \times 5$ 通り）に分解できる点が大きな違いです。実際にはシード選択・変異の種類・書き換え位置もランダムに決まるため数万回ほどかかりますが、5回すべてでクラッシュを発見し、平均0.728秒で到達しました。

## 6. 応用編：Web の脆弱性（パストラバーサル）を見つけてみる

ここまでは「例外（クラッシュ）が起きたらバグ」という前提で動かしてきました。しかし、Web アプリケーションの脆弱性の多くは例外を出さずに正常終了します。ここからは 2 章で触れた「正しさの基準への違反を検出する（Manès et al., 2021）」という考え方を使い、自作ファザーを Web 脆弱性の検知へ応用してみます。

### クラッシュしない脆弱性とテストオラクル

対象にするのは、パストラバーサル（CWE-22）と呼ばれる代表的な脆弱性です。ユーザーから受け取ったファイル名をそのままファイルパスへ結合すると、`../` を使って公開ディレクトリ外のファイルを参照できてしまう問題です（MITRE; OWASP）。

この脆弱性では、プログラム自体はエラーを出さず「公開ディレクトリ外のパス」を普通に返してしまいます。そのため、例外の有無ではなく「返されたパスが公開ディレクトリ内に収まっているか」という判定基準を用意します。テストにおいて「結果が正しいか／違反しているか」を判定する仕組みをテストオラクル（ファジングの文脈ではバグオラクルとも）と呼びます（Manès et al., 2021）。

### ターゲット関数とテストオラクルの実装

ファイルダウンロード API を想定し、段階的なバリデーションの奥に「`../` を1回だけ空文字へ置換する」という不完全なサニタイズを持つ関数 `resolve_download_path()` を用意します。

```python
import os
from pathlib import Path

BASE_DIR = "/var/www/public"


# 検証用ターゲット関数（不完全なサニタイズを持つダウンロードパス解決）
def resolve_download_path(user_input: str) -> str | None:
    if not user_input or user_input.startswith("/"):
        return None
    if not user_input.endswith(".txt"):
        return None
    sanitized = user_input
    if "../" in sanitized:
        sanitized = sanitized.replace("../", "")
    return os.path.join(BASE_DIR, sanitized)


# テストオラクル（公開ディレクトリ外を指していれば True）
def is_path_traversal(resolved_path: str, base_dir: str = BASE_DIR) -> bool:
    base = Path(base_dir).resolve()
    target = Path(resolved_path).resolve()
    return not target.is_relative_to(base)
```

`is_path_traversal()` では、単純な文字列の前方一致（`startswith()`）ではなく、Python 標準ライブラリ `pathlib` の `Path.resolve()` と `Path.is_relative_to()` を使っています。`resolve()` で `..` を解釈して実際の参照先パスへ正規化したうえで、`is_relative_to()` でディレクトリ単位の包含関係を判定するため、`/var/www/public_other/leak.txt` のような似た名前の別ディレクトリにも騙されません。

### 初期シード・簡易辞書・戻り値取得の追加

4 章で作った `fuzzer.py`（約80行）から、次の4点だけを足して `applied_web_fuzzer.py`（115行）へ拡張します。

1. 初期シードの投入：空文字 `[""]` ではなく、`["report.txt", "docs/readme.txt"]` のような正常な入力から変異を始める。拡張子チェック（`.txt`）などの前提条件を最初から満たした状態で探索できる。
2. 簡易辞書（Dictionary）と複数回変異の追加：Web パス関連のトークン `["../", "..", "/", ".txt"]` を挿入する操作 `insert_token` を追加し、1回の試行で変異を1〜3回重ねて適用する（スタック変異）。1回の変異だけでは届きにくい複数ステップ先のパターンにも対応できる。
3. 戻り値の取得：`run_with_coverage()` が `(covered, error, result)` の3つを返すように変更する。
4. オラクル判定の組み込み：ファジングループ内で `is_path_traversal(result, BASE_DIR)` が `True` になったら `[Vulnerability!]` を出力して終了する。

既存コードからの主な変更箇所（ミューテーターとループ内の判定）は次のとおりです（`applied_web_fuzzer.py` の全文は先ほどの [GitHub リポジトリ](https://github.com/kr37577/CLPWN_AdventCalendar2026_Fuzzing) に置いています）。

```python
INITIAL_SEEDS = ["report.txt", "docs/readme.txt"]
PATH_TOKENS = ["../", "..", "/", ".txt"]


def mutate_once(s: str) -> str:
    op = random.choice(["delete", "insert", "replace", "insert_token"])
    if op == "delete" and s:
        pos = random.randint(0, len(s) - 1)
        return s[:pos] + s[pos + 1 :]
    if op == "replace" and s:
        pos = random.randint(0, len(s) - 1)
        return s[:pos] + random.choice(PRINTABLE_CHARS) + s[pos + 1 :]
    if op == "insert_token":
        pos = random.randint(0, len(s))
        return s[:pos] + random.choice(PATH_TOKENS) + s[pos:]
    pos = random.randint(0, len(s))
    return s[:pos] + random.choice(PRINTABLE_CHARS) + s[pos:]


def mutate(s: str) -> str:
    for _ in range(random.randint(1, 3)):
        s = mutate_once(s)
    return s
```

```python
# greybox_fuzz() 内のオラクル判定部分
covered, error, result = run_with_coverage(resolve_download_path, candidate)

if result is not None and is_path_traversal(result, BASE_DIR):
    elapsed = time.perf_counter() - start
    normalized = Path(result).resolve()
    print(
        f"[Vulnerability!] {trial}回目 ({elapsed:.3f}秒) "
        f"入力={candidate!r} -> 解決後パス={normalized}"
    )
    return
```

### 実行結果

上限100,000回で5回連続実行した結果は以下のとおりです（環境：Python 3.12.16 / Linux）。

```text
  Run 1: 発見! 入力='..//epoCt.txt'          -> /epoCt.txt               | 試行=12,568回 | 時間=0.664秒
  Run 2: 発見! 入力='..//docC/readme.txt'    -> /docC/readme.txt         | 試行=   982回 | 時間=0.057秒
  Run 3: 発見! 入力='....//docs/readme.txt'  -> /var/www/docs/readme.txt | 試行= 1,982回 | 時間=0.105秒
  Run 4: 発見! 入力='..//docs/../readme.txt' -> /docs/readme.txt         | 試行=   368回 | 時間=0.023秒
  Run 5: 発見! 入力='..//docs/reame.txt'     -> /docs/reame.txt          | 試行=    98回 | 時間=0.006秒
  -> 成功率: 5/5 | 平均試行回数: 3,199.6回 | 平均時間: 0.171秒
```

5回すべてで1秒未満にパストラバーサルを引き起こす入力を発見し、平均は3,199.6回（0.171秒）でした。

ここで興味深いのは、ファザーが2種類の異なるバイパスを見つけた点です。

1. `....//` パターン（Run 3：`'....//docs/readme.txt'` → `/var/www/docs/readme.txt`）  
   内側の `../` だけが1回の `replace()` で除去され、外側に残った文字同士が結合して `../` が復活する、OWASP でも紹介される典型的なサニタイズ回避です。
2. `..//` パターン（Run 1, 2, 4, 5：`'..//...'` → `/...`）  
   先頭は `/` ではないため最初の拒否条件をすり抜けますが、`replace("../", "")` のあとに先頭 `/` が残ります。Python の `os.path.join(BASE_DIR, "/...")` は第2引数が絶対パスだと第1引数を捨てる仕様のため、公開ディレクトリを完全に抜けてルート配下を指してしまいました。

あらかじめ想定していた `....//` だけでなく、標準ライブラリの仕様とサニタイズの組み合わせによる別の抜け道まで自動で見つけ出せる点は、ファジングならではの特徴です。

## 7. おわりに：実装の限界と実用ツール

今回作った最小限の Greybox ファザーには、はっきりした限界もあります。4 章の `target()` が1文字ずつネストした `if` 文だったからこそ、行カバレッジで進捗を測れました。しかし、次のように1行で一括比較されていると、途中の進捗がカバレッジに現れないため Blackbox と変わらず到達できなくなります。

```python
def target(s: str) -> None:
    if s == "clpwn":  # 1文字ずつ一致しても新しい行を通らない
        raise ValueError("Crash found!")
```

AFL++ や libFuzzer のような実用ツールでは、こうした壁を越えるために次のような工夫が入っています。

* エッジカバレッジ：行単位ではなく「どの分岐からどの分岐へ移ったか」を記録し、経路の違いを細かく捉える。
* 比較命令の分解・CMPログ：複数バイトの一括比較をコンパイル時に1バイトずつへ分解したり、比較に使われた定数値を実行時に記録して入力へ反映したりする。
* サニタイザ（AddressSanitizer など）との連携：C/C++ のような言語で、クラッシュに至らない小さなメモリ破壊も検知する。

また、6 章のパストラバーサル検証で見たように、実用的なアプリケーションを対象とする場合はカバレッジ誘導だけでなく「正常な初期シード」「ドメインに合った辞書」「例外以外の異常を捉えるオラクル設計」も結果を大きく左右します。

それでも、ファジングの核になる仕組み自体は、約80〜115行の Python で十分に動かして確かめられます。興味があれば、ぜひ [GitHub リポジトリ](https://github.com/kr37577/CLPWN_AdventCalendar2026_Fuzzing) からコードを取得し、手元の環境でターゲット関数やオラクルを書き換えながら試してみてください。

## 参考文献

1. B. P. Miller, L. Fredriksen, and B. So, "An empirical study of the reliability of UNIX utilities," *Communications of the ACM*, vol. 33, no. 12, pp. 32–44, Dec. 1990. https://doi.org/10.1145/96267.96279 （参照 2026-12-05）
2. V. J. M. Manès et al., "The Art, Science, and Engineering of Fuzzing: A Survey," *IEEE Transactions on Software Engineering*, vol. 47, no. 11, pp. 2312–2331, Nov. 2021. https://doi.org/10.1109/TSE.2019.2946563 （参照 2026-12-05）
3. Andreas Zeller, Rahul Gopinath, Marcel Böhme, Gordon Fraser, and Christian Holler. *The Fuzzing Book*. CISPA Helmholtz Center for Information Security, 2024. https://www.fuzzingbook.org/ （参照 2026-12-05）
4. Python Software Foundation. "sys — System-specific parameters and functions (`sys.settrace`)." *Python 3 Documentation*. https://docs.python.org/3/library/sys.html#sys.settrace （参照 2026-12-05）
5. MITRE. "CWE-22: Improper Limitation of a Pathname to a Restricted Directory ('Path Traversal')." *Common Weakness Enumeration*. https://cwe.mitre.org/data/definitions/22.html （参照 2026-12-06）
6. OWASP Foundation. "Path Traversal." https://owasp.org/www-community/attacks/Path_Traversal （参照 2026-12-06）
7. Python Software Foundation. "pathlib — Object-oriented filesystem paths (`Path.resolve`, `Path.is_relative_to`)." *Python 3 Documentation*. https://docs.python.org/3/library/pathlib.html （参照 2026-12-06）
