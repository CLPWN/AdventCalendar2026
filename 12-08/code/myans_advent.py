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


# 問題コード内での復号コード
# cipher_dec = AES.new(padded_key, AES.MODE_ECB)
# padded_plaintext = cipher_dec.decrypt(cipher_text)
# plaintext = unpad(padded_plaintext, AES.block_size)
# print(plaintext.decode())