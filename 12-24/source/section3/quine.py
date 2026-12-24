def A():
    return r"""
def B(m):
    qm = f"def A():\n    return r\"\"\"{m}\"\"\""
    print(f"{qm}\n{m}\nB(A())")
"""

def B(m):
    qm = f"def A():\n    return r\"\"\"{m}\"\"\""
    print(f"{qm}\n{m}\nB(A())")

B(A())
