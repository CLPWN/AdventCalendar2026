# eMudhra問題とAES暗号のCTF問題
## eMudhra問題
2026年10月、インドの中間認証局であるeMudhraが運用する8つの中間認証局証明書の秘密鍵が公開鍵から瞬時に復元可能であるという深刻な欠陥が発見されました。本来、秘密鍵には簡単に推測できない大きな値を選びます。しかしながら、今回問題になった8つの秘密鍵はいずれも「256未満の小さな整数」でした。約18カ月もの間、この問題が放置されていました。

### 危険性
8つの公開鍵それぞれに対応する秘密鍵まで、第三者が知ることのできる状態になっていました。そのため、公開されている証明書から秘密鍵を計算して、攻撃者があらゆるサイトになりすます証明書を作ることが可能になっていました。

### 原因
スクリプトの誤りで弱い鍵の中間認証局証明書が作られていました。鍵を作る手順のうち、鍵を包む・ほどく（wrap/unwrap）段階で、本来の強い鍵とは別に弱い鍵の組ができ、その弱いほうがブラウザの信頼リストに登録されていました。

### 引用・出典
・[https://zenn.dev/asap/articles/f0a87086608c62](https://zenn.dev/asap/articles/f0a87086608c62) eMudhraの認証局の問題についてわかりやすく

・[https://techgym.jp/column/emudhra/](https://techgym.jp/column/emudhra/) eMudhra（emSign）問題とは？認証局の中間CA秘密鍵が復元できた事件の経緯・原因・影響と、各ソフトの対策版一覧


## AES暗号のCTF問題作成
### 問題作成
eMudhra問題を知って、その脆弱性を用いたCTFの問題を作りたいと思いました。新入生教育でAES暗号を紹介していたので、簡単なAES暗号のCTF問題を作ろうと決めました。
問題コードは以下の通りです。今回はpythonで作りました。
```python=
import os
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

flag = os.environ.get("FLAG", "dummy{dummyflaaaaaaaaag}")
padded_f = pad(flag.encode(),16)

key = os.urandom(1)
padded_key = pad(key, 16)

cipher = AES.new(padded_key, AES.MODE_ECB)

cipher_text = cipher.encrypt(padded_f)
print(cipher_text.hex())
```

目的のフラグを上のコードで暗号化して得られた暗号文がこちらです。
1c8534105c9163bab0667c78efba6a9c5ef929882f569eda7e1beb31e645df4f

### 解答
以下に私が考えたフラグをゲットするコードとその説明を記します。
```python=
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

def AES_dec(cipher_text, key):
    cipher = AES.new(key, AES.MODE_ECB)
    padded_plaintext = cipher.decrypt(cipher_text)
    plaintext = unpad(padded_plaintext, AES.block_size)
    return plaintext

cipher_text = bytes.fromhex(input("cipher_text:"))

for i in range(256):
    i_hex = f"{i:02x}"
    i_bytes = bytes.fromhex(i_hex)
    padded_i = pad(i_bytes, 16)
    try:
        flag = AES_dec(cipher_text, padded_i)
        print(flag.decode())
    except:
        continue
```

最初に、AES暗号の復号化処理を関数にしました。引数には暗号文と鍵を指定して、返り値はパディングを外した平文（フラグ）です。今回の問題コードで注目すべき脆弱性は問題コードの8行目の共通鍵生成のところです。1バイトのランダムな値を共通鍵として設定して、パディングすることで暗号化できるようになっています。とても小さな値が鍵として使われてしまっています。これはeMudhra問題で問題点とされた部分でした。したがって、ブルートフォースアタックでフラグを求めることができてしまいます。具体的には、1バイトで表現できる0~255の数を1個ずつ共通鍵であるかどうか調べていけば良いです。それをしているのが後半のforループの処理です。0から255まで1つづつ走査していきます。整数をバイト列に変換してAES暗号の復号化関数に渡して、返ってきた平文をデコードして表示しています。暗号化の時に使った鍵の値と一致しないと復号化の過程やデコードするところでエラーになってしまうのでtry-except節を用いました。

### 実行結果
解答のコードを実行した結果が以下の通りです。フラグを得ることができました。
![get_flag](./images/get_flag.png)
短い文章でしたが、ここまで読んでいただき、ありがとうございました。
