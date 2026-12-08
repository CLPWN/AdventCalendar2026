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
