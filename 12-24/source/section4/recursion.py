def A():
    return r"""
def B(m):
    import sys
    qm = f"def A():\n    return r\"\"\"{m}\"\"\""
    return (f"{qm}\n{m}\nT(*B(A()))", sys.argv)

def T(me, w):
    import sys
    print(me, file=sys.stderr)
    n = int(w[1])
    s = 0
    for i in range(n+1):
        s += i
    print(s)
"""

def B(m):
    import sys
    qm = f"def A():\n    return r\"\"\"{m}\"\"\""
    return (f"{qm}\n{m}\nT(*B(A()))", sys.argv)

def T(me, w):
    import sys
    print(me, file=sys.stderr)
    n = int(w[1])
    s = 0
    for i in range(n+1):
        s += i
    print(s)

T(*B(A()))
