iv = "fbe3d71b02b1d1c5fdb84d27df804dc6"

iv_1 = bytes.fromhex(iv)

old_plain = b'{"name": "alpaca'
new_plain = b'{"name" : "llama'
mid = bytes(x ^ y for x, y in zip(old_plain, iv_1))

new_iv = bytes(x ^ y for x, y in zip(mid, new_plain))

print(new_iv.hex())

