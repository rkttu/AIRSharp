"""Independent imperative oracle and hidden business cases for the 016 study."""
MIN, MAX = -2147483648, 2147483647
DOMAINS = ("inventory", "approval", "sla")
SIZES = (1, 10, 100)


def checked(value):
    if not MIN <= value <= MAX:
        raise OverflowError
    return value


def legacy(domain, a, b, issued):
    if domain == "inventory":
        return max(0, a - b)
    if domain == "approval":
        return b if issued or b != 1 else (2 if a <= 10000 else 4)
    return checked(a + 60)


def policy(domain, task, stage, a, b, flag, issued):
    if issued or not flag or stage == 0:
        return legacy(domain, a, b, issued)
    final = stage == 2
    if domain == "inventory":
        available = max(0, a - b)
        if task == 1:
            return max(0, available - 3) if not final or a >= 20 else available
        if task == 2:
            return max(0, a - max(b - 2, 0)) if not final or b >= 5 else available
        if task == 3:
            return min(available, 11 if final and a >= 25 else 7)
        minimum = 6 if final and b >= 12 else 4
        return available if available >= minimum else 0
    if domain == "approval":
        if task == 1 and b == 1:
            return 2 if a <= (14000 if final else 12000) else 4
        if task == 2 and b == 0 and (not final or a >= 500):
            return 1
        if task == 3 and b == 3 and a <= 2000:
            return 0 if final and a <= 1000 else 1
        if task == 4 and b == 4:
            if a <= 2500:
                return 2
            if final and a >= 5000:
                return 3
        return legacy(domain, a, b, issued)
    if task == 1:
        return checked(checked(a + 60) + (min(b, 30) if final else b))
    if task == 2:
        return checked(a + (50 if final and b >= 10 else 40))
    if task == 3:
        extension = 30 if final and b >= 40 else (20 if b >= 15 else 0)
        return checked(checked(a + 60) + extension)
    debit = 0 if final and b <= 5 else min(b, 20)
    return checked(a + (60 - debit))


def axes(domain, task):
    if domain == "inventory":
        boundary = (
            [(n, 2) for n in (4, 5, 6, 19, 20, 21)],
            [(a, b) for a in (0, 3, 5) for b in (0, 1, 2, 4, 5, 6)],
            [(n, b) for n, b in ((24, 0), (25, 0), (26, 0), (7, 1), (8, 1), (9, 1), (25, 15), (25, 14), (25, 13))],
            [(b + available, b) for b in (11, 12, 13) for available in (3, 4, 5, 6, 7)],
        )[task - 1]
        return list(dict.fromkeys(boundary + [(0, 0), (0, 9), (MAX, 0), (MAX, MAX), (0, MAX)]))
    if domain == "approval":
        limits = ((10000, 12000, 14000), (499, 500), (1000, 2000), (2500, 5000))[task - 1]
        state = (1, 0, 3, 4)[task - 1]
        return list(dict.fromkeys(
            [(v, s) for v in (0, MAX) for s in range(5)] +
            [(v, state) for t in limits for v in (t - 1, t, t + 1)] + [(10000, 1), (10001, 1)]))
    pauses = ((29, 30, 31), (9, 10, 11), (14, 15, 16, 39, 40, 41), (4, 5, 6, 19, 20, 21))[task - 1]
    times = (MAX - 91, MAX - 90, MAX - 89, MAX - 61, MAX - 60, MAX - 59,
             MAX - 51, MAX - 50, MAX - 49, MAX - 41, MAX - 40, MAX - 39, MAX)
    return list(dict.fromkeys(
        [(10, p) for p in (0, *pauses, MAX)] + [(a, p) for a in times for p in (0, pauses[1])]))


def expected(domain, task, stage, args, offset=0):
    a, b, flag, issued = args
    try:
        if domain == "approval":
            a = checked(a + offset)
        else:
            b = checked(b + offset)
        return {"value": policy(domain, task, stage, a, b, flag, issued)}
    except OverflowError:
        return {"failure": "overflow"}


def cases(domain, task, stage, indexes, first):
    seeds = axes(domain, task)
    rows = []

    def add(method, args, use_stage, category, offset=0):
        rows.append(dict(method=method, args=args, category=category,
                         expected=expected(domain, task, use_stage, args, offset)))

    if first:
        for a, b in seeds:
            for flag in (False, True):
                for issued in (False, True):
                    add("Policy", [a, b, flag, issued], stage, "boundary")
    for index in indexes:
        a, b = seeds[index % len(seeds)]
        add(f"Reader{index:03}", [a, b, True, False], stage, "changed", index % 3)
        add(f"Projection{index:03}", [a, b, True, False], stage, "propagated", index % 3)
        add(f"Projection{index:03}", [a, b, True, True], stage, "issued", index % 3)
    for a, b in seeds[:2]:
        for issued in (True, False):
            add("Unchanged", [a, b, True, issued], 0, "non-target")
    return rows
