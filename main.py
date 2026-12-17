"""Futoshiki Blitz solver.

Bitmask domains per cell, queue-driven propagation (singleton values leave
their row/column, each inequality trims the other cell's bound), hidden
singles on dirty rows/columns only, and MRV branching that prefers the
most inequality-constrained cell among two-value cells. Values are tried
in ascending order. Reads the batch from the single .in file in
MAKEFUN_INPUT_DIR (fallback /input) and writes the solved grids to the
matching .out file in MAKEFUN_OUTPUT_DIR (fallback /output).
"""

import os

# Per-mask tables for masks up to 8 bits (values 1..8).
# LT[m]: values below the largest value in m; GT[m]: values above the
# smallest value in m; PC[m]: popcount of m.
LT = [0] * 256
GT = [0] * 256
PC = [0] * 256
for _m in range(1, 256):
    LT[_m] = (1 << (_m.bit_length() - 1)) - 1
    _low = _m & -_m
    GT[_m] = 255 ^ ((_low << 1) - 1)
    PC[_m] = bin(_m).count("1")

_STRUCT = {}


def structures(n):
    """Peers, row/column units and per-cell unit bitmasks for size n."""
    s = _STRUCT.get(n)
    if s is None:
        peers = []
        for r in range(n):
            for c in range(n):
                ps = [r * n + cc for cc in range(n) if cc != c]
                ps += [rr * n + c for rr in range(n) if rr != r]
                peers.append(tuple(ps))
        units = []
        for r in range(n):
            units.append(tuple(range(r * n, r * n + n)))
        for c in range(n):
            units.append(tuple(rr * n + c for rr in range(n)))
        ubits = tuple(
            (1 << (i // n)) | (1 << (n + i % n)) for i in range(n * n))
        s = (tuple(peers), tuple(units), ubits)
        _STRUCT[n] = s
    return s


def solve_one(n, givens, ineqs):
    peers, units, ubits = structures(n)
    full = (1 << n) - 1
    cells = n * n
    # adj[i]: (j, 1) when i < j, (j, 0) when j < i.
    adj = [[] for _ in range(cells)]
    for a, b in ineqs:
        adj[a].append((b, 1))
        adj[b].append((a, 0))
    adj = [tuple(x) for x in adj]
    deg = [len(x) for x in adj]
    masks0 = [full] * cells
    stack0 = []
    for i, v in enumerate(givens):
        if v:
            masks0[i] = 1 << (v - 1)
            stack0.append(i)
    seen = set(stack0)
    for a, b in ineqs:
        if a not in seen:
            seen.add(a)
            stack0.append(a)
        if b not in seen:
            seen.add(b)
            stack0.append(b)
    lt, gt, pc = LT, GT, PC

    def search(masks, stack, root):
        # dirty: bitmask of row/column units needing a hidden-single scan.
        dirty = (1 << (2 * n)) - 1 if root else ubits[stack[0]]
        while True:
            while stack:
                i = stack.pop()
                m = masks[i]
                if m & (m - 1) == 0:  # singleton: clear peers
                    nmask = ~m
                    for p in peers[i]:
                        pm = masks[p]
                        if pm & m:
                            nm = pm & nmask
                            if not nm:
                                return None
                            masks[p] = nm
                            stack.append(p)
                            dirty |= ubits[p]
                for j, less in adj[i]:
                    jm = masks[j]
                    nm = jm & (gt[m] if less else lt[m])
                    if nm != jm:
                        if not nm:
                            return None
                        masks[j] = nm
                        stack.append(j)
                        dirty |= ubits[j]
            if not dirty:
                break
            todo = dirty
            dirty = 0
            assigned = []
            while todo:
                low = todo & -todo
                unit = units[low.bit_length() - 1]
                todo ^= low
                once = 0
                twice = 0
                for i in unit:
                    m = masks[i]
                    twice |= once & m
                    once |= m
                if once != full:
                    return None  # a value has no cell left in this unit
                singles = once & ~twice
                if singles and twice:
                    for i in unit:
                        m = masks[i]
                        hit = m & singles
                        if hit and m != hit:
                            if hit & (hit - 1):
                                return None
                            masks[i] = hit
                            assigned.append(i)
                            dirty |= ubits[i]
            if not assigned and not dirty:
                break
            stack = assigned
        # Branch on the fewest-values cell; among two-value cells prefer
        # the one tied into the most inequalities.
        best = -1
        best_pc = 99
        best_deg = -1
        for i in range(cells):
            p = pc[masks[i]]
            if 1 < p < best_pc or (p == best_pc == 2 and deg[i] > best_deg):
                best = i
                best_pc = p
                best_deg = deg[i]
        if best < 0:
            return masks
        mm = masks[best]
        while mm:
            b = mm & -mm
            mm ^= b
            child = masks[:]
            child[best] = b
            r = search(child, [best], False)
            if r is not None:
                return r
        return None

    sol = search(masks0, stack0, True)
    return [m.bit_length() for m in sol]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    # The harness places exactly one batch file in the input directory.
    names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    name = names[0] if names else sorted(os.listdir(in_dir))[0]
    with open(os.path.join(in_dir, name), "rb") as fh:
        nums = list(map(int, fh.read().split()))
    pos = 1
    out_lines = []
    for _ in range(nums[0]):
        n, k = nums[pos], nums[pos + 1]
        pos += 2
        givens = nums[pos:pos + n * n]
        pos += n * n
        ineqs = []
        for _ in range(k):
            r1, c1, r2, c2 = nums[pos:pos + 4]
            pos += 4
            ineqs.append((r1 * n + c1, r2 * n + c2))
        sol = solve_one(n, givens, ineqs)
        for r in range(n):
            out_lines.append(" ".join(map(str, sol[r * n:(r + 1) * n])))
    out_path = os.path.join(out_dir, name[:-3] + ".out")
    try:
        with open(out_path, "w") as fh:
            fh.write("\n".join(out_lines) + "\n")
    except FileNotFoundError:
        os.makedirs(out_dir, exist_ok=True)
        with open(out_path, "w") as fh:
            fh.write("\n".join(out_lines) + "\n")


main()
