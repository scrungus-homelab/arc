"""Find the first possible match, including on repeated keys."""


def lower_bound(rows, target):
    start, end = 0, len(rows)
    while start < end:
        middle = (start + end) // 2
        if rows[middle] < target:
            start = middle + 1
        else:
            end = middle
    return start
