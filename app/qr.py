"""A QR code for a web address, up to 42 letters: always the 29 x 29 size, medium error correction, pattern 0."""
N, DATA, CHECK = 29, 44, 26         # squares a side, then bytes of content and of error correction


def times(a, b):
    """Multiplies two bytes the way QR codes do."""
    out = 0
    while b:
        out ^= a * (b & 1)
        a, b = a << 1 ^ (0x11D if a & 0x80 else 0), b >> 1
    return out


def checks(data):
    gen, root = [1], 1
    for _ in range(CHECK):
        gen = [a ^ times(b, root) for a, b in zip(gen + [0], [0] + gen)]
        root = times(root, 2)
    left = list(data) + [0] * CHECK
    for i in range(len(data)):
        for k, c in enumerate(gen[1:], i + 1):
            left[k] ^= times(c, left[i])
    return bytes(left[-CHECK:])


def code(text):
    """-> 29 strings of 0 and 1, where 1 is dark. It needs a light edge 4 squares wide around it."""
    raw = text.encode()
    if len(raw) > DATA - 2:
        raise ValueError("too long for this QR code")
    bits = f"0100{len(raw):08b}" + "".join(f"{b:08b}" for b in raw) + "0000"
    data = int(bits, 2).to_bytes(len(bits) // 8, "big")
    data += (b"\xec\x11" * DATA)[:DATA - len(data)]
    stream = iter("".join(f"{b:08b}" for b in data + checks(data)))
    m = [[None] * N for _ in range(N)]
    for r, c in ((3, 3), (3, N - 4), (N - 4, 3)):                       # the three big corner squares, with their light edges
        for y in range(max(0, r - 4), min(N, r + 5)):
            for x in range(max(0, c - 4), min(N, c + 5)):
                m[y][x] = int(max(abs(y - r), abs(x - c)) not in (2, 4))
    for y in range(-2, 3):
        for x in range(-2, 3):
            m[22 + y][22 + x] = int(max(abs(y), abs(x)) != 1)
    for i in range(8, N - 8):
        m[6][i] = m[i][6] = 1 - i % 2
    for i, bit in enumerate(reversed("101010000010010")):               # says: medium correction, pattern 0. It's there twice
        bit = int(bit)
        if i < 8:
            m[i + (i > 5)][8] = m[8][N - 1 - i] = bit
        else:
            m[8][7 if i == 8 else 14 - i] = m[N - 15 + i][8] = bit
    m[N - 8][8] = 1
    up = True
    for right in (28, 26, 24, 22, 20, 18, 16, 14, 12, 10, 8, 5, 3, 1):  # two columns at a time, up then down, past column 6
        for y in range(N - 1, -1, -1) if up else range(N):
            for x in (right, right - 1):
                if m[y][x] is None:
                    m[y][x] = int(next(stream, "0")) ^ ((x + y) % 2 == 0)
        up = not up
    return ["".join(map(str, row)) for row in m]
