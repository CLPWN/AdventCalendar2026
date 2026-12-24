# ショルダーハッキング対策ボタン

見られたくないものを見ていた時に見られそうになった時のボタンを作ってみた。

## 出来上がるまでの過程
最初は右も左も分からなかったので、まず「どのように制御してみたいか」から考えました。最近 Linux について調べることが多かったため、せっかくなら OS の仕組みを使って制御してみることにしました。システムコールを直接たたいて学べるよう、言語は C 言語を選びました。

次に Linux のキャラクタデバイスの仕組みを使って、デバイスをファイルとして開き、Raspberry Pi Pico（以下、Pico）から送られてくる `"PUSH"` という文字列を読み取ることでボタンが押されたことを検知し、Windows のブラウザを起動する仕組みにしようと思いました。

しかし、USBを挿しても Linux にデバイスが認識されない...

物理 PC を管理している OS は Windows で、WSL2 はその上に作られた独立した仮想マシンの中で Linux カーネルを動かしているだけなので、そのままでは認識されません。

そこで AI に聞いてみると、`usbipd-win` というツールがあることを知りました。

これを使えば、Windows PC に挿した物理 USB 機器を WSL2 にそのまま渡して使えるようにできるらしいです。

ということで無事に Linux で Pico を認識することができました。これでプログラムを実行してボタンを押すと動くはずです。

と思っていましたが、
何だこれ `Permission denied`？ `open()` が失敗していました。原因を調べると、Linux は USB 機器を認識すると、`udevd` という管理デーモンが自動で `/dev/ttyACM0` を作るのですが、その初期状態の権限は次のようになっています。

```text
crw-rw---- 1 root dialout 166, 0 ... /dev/ttyACM0
```

見てみると、一般ユーザーには権限が何もないことが分かります。かといって毎回 `sudo` で実行すると、プログラムにバグがあったら危険です。

そこで、シリアルポートへのアクセス権限を持つ `dialout` グループに自分のユーザーを追加しました。

これでプログラムを起動してボタンを押すと、うまくいきました。

でもターミナルを開いている間だけ動かすのはだるいですね。Pico を挿している間は、いつでも裏側で勝手に動いていてほしいと思いました。

調べてみると、Ubuntu には `systemd` というプログラムを常時実行させる仕組みがあり、起動時に `~/.config/systemd/user/` の中身を読むらしいです。

そこで、この直下に拡張子が `.service` の設定ファイルを作り、C プログラムの実行ファイルをフルパスで登録しました。

これでターミナルを閉じていてもバックグラウンドでずっと `"PUSH"` を待ち続けてくれます。

Ubuntu 側では自動化ができましたが、Windows 側で毎回 Pico をアタッチするのがだるいので、タスクスケジューラを使いました。

やっと想定通り動かすことができました。

![ボタンを押してブラウザを起動している様子](image.png)


## 実装の全体像（データの流れ）
1. 事前に `usbipd-win` で Windows に接続した USB ポートを WSL2 へアタッチしておく。
2. Raspberry Pi Pico のボタンを押す。
3. USB シリアル通信で `"PUSH"` という文字列が送信され、WSL2 側のデバイスファイル（`/dev/ttyACM0`）に届く。
4. Ubuntu 上の C プログラムがデバイスファイルから `"PUSH"` を検知する。
5. `cmd.exe` を呼び出して Windows 側のブラウザを自動起動する。

## 基礎知識
この制作物を作るために必要な知識を簡単にまとめていきます。

### USBシリアル通信
コンピュータにおいて、シリアル通信とは、バス上を一度に1ビットずつ逐次的にデータを送ることをいいます。
Linux が USB 接続のシリアル通信機器を認識したときは、`ttyACM0` というような名前が自動で `/dev` の直下に作成されます。`tty` は teletypewriter、`ACM` は Abstract Control Model の略です。

### ファイルディスクリプタ
ファイルディスクリプタは、オープンされたファイルや入出力リソースを識別するための非負の整数値です。
プロセスがリソースにアクセスする際に、OS が割り当てる識別子として機能します。

### システムコール
ユーザー空間と OS をつなぐ仕組みです。

### Raspberry Pi Pico（マイコン）
組み込み機器の制御などに使われる小型のマイコンボードです。

### Windows
Linux はデバイスもすべてファイルとして扱うのに対し、Windows はオブジェクト指向で、資源ごとに専用のオブジェクトで管理しています。また、システムコールは非公開で、必ず API 経由で呼んでいます。

### Daemon（デーモン）
デーモンとは、UNIX、Linux、macOS などの Unix 系マルチタスクオペレーティングシステムにおいて、主にバックグラウンドで動作するプロセスです。

### シリアルポート
シリアルポートとは、情報を一度に1ビットずつ送受信するシリアル通信の物理インターフェースです。

## 実装

今回の仕組みは大きく分けて3つの部品でできています。

1. **Linux 側（C プログラム）**：`"PUSH"` が届いたら Windows のブラウザを開く見張り番
2. **systemd 設定**：見張り番をログイン時に自動起動し、止まっても復活させる仕組み
3. **マイコン側（Raspberry Pi Pico）**：ボタンが押されたら `"PUSH"` を送ります

それぞれ中身を見ていきます。

### 1. Linux 側（C プログラム）：`"PUSH"` を待ち受ける見張り番
やっていることはシンプルで、**「USB の向こうから `"PUSH"` が届くのを待ち続け、届いたらブラウザを開く」** だけです。
コードは少し長く見えますが、ポイントは次の3つです。

- **① USB 機器を「普通のファイル」として開く（`open`）**  
  Linux では USB 機器もテキストファイルと同じように扱えます。`open("/dev/ttyACM0", ...)` で Pico との通信口を開きます。
- **② `"PUSH"` が届くまでひたすら待つ（`while` + `read` + `strstr`）**  
  `read()` は「データが来るまで待つ」命令です。文字が届いたら改行を取り除き、`"PUSH"` が含まれているかを確認します。
- **③ 自分の分身を作ってブラウザを開く（`fork` + `execvp`）**  
  `execvp()` は「自分自身を別プログラム（今回は `cmd.exe`）に変身させる」命令なので、そのまま実行すると**見張り番自身が消えて1回きりで終わってしまいます**。  
  そこでまず `fork()` で自分の分身（子プロセス）を作り、分身だけを `cmd.exe` に変身させます。こうすることで、本体はずっと見張り続けられます。

```c
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>

int main(int argc, char *argv[]) {
    // systemd のログ (journalctl) に printf の内容がすぐ出るようにする
    setvbuf(stdout, NULL, _IOLBF, 0);

    // 引数でデバイスパスが渡されればそれを使い、なければ /dev/ttyACM0 を使う
    const char *path = (argc > 1) ? argv[1] : "/dev/ttyACM0";
    char *cmd_argv[] = {"/mnt/c/Windows/System32/cmd.exe", "/c", "start", "", "https://eelslap.com/", NULL};

    // これから操作したいファイルを開く（失敗したらループせず即終了）
    int fd = open(path, O_RDONLY);
    if (fd == -1) {
        perror("open");
        return 1;
    }

    char buf[64];
    // ファイルからのデータを読み込む
    // 63バイトにしているのは、後で文字列の終わりを示す'\0'を書き込むため
    while (1) {
        ssize_t n = read(fd, buf, sizeof(buf) - 1);

        if (n > 0) {
            // C言語が使える文字列として読み込んだデータの末尾に終端文字を付ける
            buf[n] = '\0';
            // 末尾の改行文字を見つけ'\0'に置き換える
            buf[strcspn(buf, "\r\n")] = '\0';

            // bufの中身に"PUSH"が含まれていたら成功、そうでないなら別の合図と表示
            if (strstr(buf, "PUSH") != NULL) {
                printf("成功\n");
                // 現在のプログラム(親プロセス)を丸ごとコピーして、もう1つ同じプログラムを生み出す(子プロセス)
                pid_t pid = fork();
                if (pid == -1) {
                    perror("fork");
                // fork()の戻り値が0の時、子プロセスが生成できたことを意味する
                // 子プロセス自身をcmd.exeに変え、指定したURLをブラウザで開く
                } else if (pid == 0) {
                    execvp(cmd_argv[0], cmd_argv);
                    perror("execvp");
                    _exit(1);
                } else if (pid > 0) {
                    waitpid(pid, NULL, 0);
                }
            } else {
                printf("別の合図\n");
            }
        // 入力の終わり（USBが抜かれたなど）
        } else if (n == 0) {
            printf("EOF\n");
            break;
        // 読み取りエラー（切断時など）
        } else if (n == -1) {
            perror("read");
            break;
        }
    }

    close(fd);
    return 0;
}
```

### 2. systemdの設定：死んだ見張り番を復活させる設定
ターミナルを閉じても裏側で動き続けてくれるように、`~/.config/systemd/user/shoulder-button.service` に次のような「指示書」を書いています。

```ini
[Unit]
Description=Shoulder Hack Button Watcher

[Service]
ExecStart=/home/<ユーザー名>/git/raspai/shoulder-hack-button/build/watcher
Restart=always
RestartSec=2

[Install]
WantedBy=default.target
```

中身を日本語に訳すと、次の3点だけです。

- `ExecStart=...` ：「このプログラムを起動してね」
- `Restart=always` / `RestartSec=2` ：「USB を抜くなどして止まっても、2秒後に自動で復活させてね」
- `WantedBy=default.target` ：「Ubuntu にログインしたら自動で始めてね」

### 3. マイコン側（Raspberry Pi Pico）：押した瞬間1回だけ `"PUSH"` を送る
マイコン側は **CircuitPython** で実装しています。

![マイコンとスイッチの接続と押下検知の仕組み](image-1.png)

今回の実装で使う Raspberry Pi Pico の主な機能は次の2つです。

- GPIO ピンの電気的な状態（電圧が High か Low か）を読み取ること
- USB ケーブル越しに PC へ文字データを送ること（シリアル通信）

ここでの一番の工夫は、**「ボタンを押した瞬間1回だけ」を拾っていること**です。  
もし単純に「ボタンが押されていたら送信」と書くと、指を置いているあいだ何十回も `"PUSH"` が連射され、**ブラウザのタブが無限に開いてしまいます**。

そこで、次のように判定しています。

1. **準備（内蔵プルアップ）**：`GP15` の内部プルアップ抵抗を有効にします。これにより、ボタンを離しているときは `True`、押して `GND` とつながると `False` になります。
2. **押した瞬間だけ検知**：1つ前の状態（`prev`）と今の状態（`curr`）を比べ、`prev == True and curr == False`（離していた状態から押された瞬間）の1回だけを拾います。
3. **送信とクールタイム**：検知したら `print("PUSH")` で USB 経由で PC へ送信します（CircuitPython では `print()` がそのまま USB シリアル送信になります）。直後に `time.sleep(0.3)` を入れて、スイッチの微細な誤反応（チャタリング）による二重送信も防いでいます（普段は `0.01` 秒おきに状態を確認）。

以下はマイコンのコードです。

```python
import time
import board
import digitalio

button = digitalio.DigitalInOut(board.GP15)
button.direction = digitalio.Direction.INPUT
button.pull = digitalio.Pull.UP
prev = True
while True:
    curr = button.value
    if prev == True and curr == False:
        print("PUSH")
        time.sleep(0.3)
    prev = curr
    time.sleep(0.01)
```

## 参考文献

- [Pico microcontroller boards - Raspberry Pi Documentation](https://www.raspberrypi.com/documentation/microcontrollers/raspberry-pi-pico.html)
- [USB デバイスを接続する - WSL（Microsoft Learn）](https://learn.microsoft.com/ja-jp/windows/wsl/connect-usb)
- [Linuxのシステムコールとは？仕組みと代表例とstraceでの確かめ方（ファイヤープロジェクト）](https://www.fireproject.jp/linux-system-call-towa/)
- [systemd を使用して WSL で Linux サービスを管理する（Microsoft Learn）](https://learn.microsoft.com/ja-jp/windows/wsl/systemd)
