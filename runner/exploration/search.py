from bounds import lower_bound


def lookup(rows, target):
    ordered = sorted(rows)
    index = lower_bound(ordered, target)
    return index < len(ordered) and ordered[index] == target
