# AES問題を解いてみた

## 1. はじめに

AlpacaHackサイトから、**Paca Paca Authenticator**(crypto)という問題を解いてみました。

## 2. 暗号の基礎知識
まず、現在コンピュータで使われている暗号は、暗号化と復号化のときに使う鍵が同じか（**共通鍵暗号**）違うか（**公開鍵暗号**）により、分けられます。また、その暗号はブロック単位でデータを一度に処理する**ブロック暗号**か、データの流れを順次処理していく**ストリーム暗号**かによりまた分類されます。例として、AES暗号は共通鍵暗号で、ブロック暗号です。


### 2-1. 共通鍵暗号
この暗号を実現する一つの方法としてXORを紹介します。
暗号化したいビット列に同じビット数の異なるビット列（鍵）をXORして暗号文を作り、この暗号文に同じ鍵でまたXORしたら、元の平文を得ることができます。ここで重要なのは鍵がわからない限り、解読されることは不可能です。その理由は鍵が推測されたとしても、その鍵により復号されたものが、元の平文と同じなのかを判別する手段がないからです。


### 2-2. モード
AES暗号は一回ごとに16バイトを暗号化するのですが、もし100バイトを暗号化することになったら、どう処理するでしょうか。
このようなブロック暗号は長い平文全体に対して、ブロック暗号アルゴリズムをブロックごとに繰り返す必要があり、この繰り返しの方法のことをモードといいます。
この問題では主に使われる5つのモードの中でCBCというモードが使われています。

#### 2-2-1. CBCモード(Cipher Block Chaining)
16バイトごとに内容が繰り返される長い平文データをそのまま16バイトずつ暗号化すると、暗号文から解読の手がかりが見つかるかもしれません。なのでAESに元の平文ブロック（16バイト）をそのまま入れず、前処理のように先に初期化ベクトルや暗号文ブロックとXORさせた後にAESに入れることでこの問題が解決できます。
ここで初期化ベクトルとは、一番最初の平文ブロックをCBCモードでXORさせるとき、暗号文ブロックの代わりに使われる任意の16バイト列です。今回の問題もこの初期化ベクトルとのXOR演算がメインになっています。

- Padding
AESはちょうど16バイトのデータしか暗号化しないので、もしデータが16バイトを満たしていない場合、その空いているバイトを埋める必要があります。もしデータが43バイトだったら、最初にpad関数で5バイト分詰めてからAES関数に入れます。



![CBC](./images/cbc_mode_encryption.jpg)


## 3. 問題
問題のソースコードは以下のようになります。
```
from Crypto.Util.Padding import pad, unpad
from Crypto.Cipher import AES
import os
import json

aes_key = os.urandom(16)
flag = os.environ.get("FLAG", "Alpaca{dummy}")

def register(username, message):
    data = json.dumps({"name": username, "message": message}).encode()
    cipher = AES.new(aes_key, AES.MODE_CBC)
    token = cipher.encrypt(pad(data, 16))
    print("[debug]", cipher.iv.hex())
    return token

def login(iv, token):
    data = unpad(AES.new(aes_key, AES.MODE_CBC, iv=iv).decrypt(token), 16)
    data = json.loads(data)
    return data["name"], data["message"]


token = register("alpaca", "paca paca!")
print("This is your login token:", token.hex())

print("Oops! I forgot to save the iv, so I can't decrypt the token! Do you know it?")
iv = bytes.fromhex(input("help me> "))

try:
    username, message = login(iv, token)
except Exception as e:
    print("something wrong:", e)
    exit(1)

if username == "alpaca":
    print("paca paca!")
    print("Thanks! That really helped!")
elif username == "llama":
    print("llama!?!!?", flag)
    print("Oh no, I accidentally leaked the flag...")
else:
    print(f"{username}... who are you?")
```

pycryptodomeというモジュールからAES暗号とpad, unpad関数が使えます。


## 4. 解説
この問題は`username`のalpacaをllamaに変えるとflagが得られる問題です。つまり、最初の平文16バイトと初期化ベクトルIVをXORした結果を求めてから、後で自分が設定した`IV_1`とのXOR演算の結果がalpacaではなく、llamaになれば良いです。

平文全体の最初の16バイトはどこからどこまでかを調べてみると、b'**{"name": "alpaca**'のboldの部分に当たります。これを`old_plain`変数とします。

次にold_plain⊕IVの値を`mid`とすると、（⊕＝XOR)
これからmid⊕new_iv＝new_plainになるような`new_iv`を見つける問題になります。
ここで注意すべきことは、`new_plain`を作るときに16バイトを満たす必要があるので、空白などを用いてバイト数を調整します。
```
new_plain_1 = b'{"name": "llama'　-> 15bytes
new_plain_2 = b'{"name" : "llama' -> 16bytes
```
![cbc_decrypt](./images/cbc_mode_decryption.png)
後は16バイトの`new_plain`と`mid`をXORした結果の`new_id`が求まります。これでlogin関数が呼ばれたとき、`mid`に`new_id`をXORし、復号化した一番最初の平文が改ざんされてalpacaの代わりにllamaになります。


## 5. 解答
```
iv = "f567f45d85f1d0d78ec61ff13331d7ab"
iv_1 = bytes.fromhex(iv)

old_plain = b'{"name": "alpaca'
new_plain = b'{"name" : "llama'

mid = bytes(x ^ y for x, y in zip(old_plain, iv_1))

new_iv = bytes(x ^ y for x, y in zip(mid, new_plain))
print(new_iv.hex())
```


## 6. おわりに
ここまで読んでいただき、ありがとうございました。
今回はブロック暗号と共通鍵暗号のAES暗号を扱いましたが、今後は公開鍵暗号やストリーム暗号にも挑戦してみたいと思います。
