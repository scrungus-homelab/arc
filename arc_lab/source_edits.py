"""A bounded text-only codec for a registered single-file replacement contract."""
import hashlib


MAX_SOURCE = 32768
MAX_ENVELOPE = 16384
PREFIX = "Return JSON with path,base_sha256,source (complete replacement for "


class Rejected(ValueError):
    pass


class AnchorRejected(Rejected):
    def __init__(self, subtype, index, source, edits):
        super().__init__(subtype)
        self.diagnostic = {"subtype": subtype, "edit_index": index,
                           "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                           "edits": []}
        # Only references into the pinned source can be reconstructed locally.
        # Unmatched arbitrary worker text never enters the diagnostic archive.
        for edit in edits:
            entry = {}
            for key in ("old", "new"):
                text = edit[key]
                offset = source.find(text)
                entry[key] = {"chars": len(text), "source_char_offset": offset if offset >= 0 else None}
            self.diagnostic["edits"].append(entry)


def enabled(context):
    path = context.get("path")
    return (isinstance(path, str) and isinstance(context.get("source"), str)
            and isinstance(context.get("instructions"), str)
            and context["instructions"].startswith(f"{PREFIX}{path})."))


def packet(context):
    source = context["source"].encode()
    if len(source) > MAX_SOURCE or hashlib.sha256(source).hexdigest() != context["base_sha256"]:
        raise ValueError("invalid registered source snapshot")
    instructions = context["instructions"].split(").", 1)[1]
    return dict(context, instructions=(
        "Return a JSON object with result containing either path and edits or only reason (a nonempty explanation up to 4096 UTF-8 bytes). Each edit has old and new strings. "
        "Use one or more disjoint exact anchors, each unique in the original source. Include only changed "
        "regions and enough surrounding text to identify each location. No prose or full-file echo. "
        "The controller applies these edits to this pinned source and runs the registered evaluator. "
        "The final JSON must fit 16384 UTF-8 bytes. " + instructions))


def apply(context, answer):
    if not isinstance(answer, dict) or set(answer) != {"path", "edits"}:
        raise Rejected("wrong_fields")
    if answer["path"] != context["path"]:
        raise Rejected("outside_path")
    edits = answer["edits"]
    if not isinstance(edits, list) or not edits:
        raise Rejected("edit_count")
    # Bound direct callers too. Even {"old":"","new":""} needs 19 bytes.
    if len(edits) > MAX_ENVELOPE // 19:
        raise Rejected("envelope_size")
    source = context["source"]
    spans = []
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"old", "new"} or not all(isinstance(v,str) for v in edit.values()):
            raise Rejected("wrong_fields")
    for index, edit in enumerate(edits):
        old,new = edit["old"],edit["new"]
        if not old or old == new:
            raise Rejected("unchanged")
        offset = source.find(old)
        if offset < 0:
            raise AnchorRejected("missing_anchor", index, source, edits)
        if source.find(old, offset+1) >= 0:
            raise AnchorRejected("duplicate_anchor", index, source, edits)
        spans.append((offset,offset+len(old),new))
    end = 0
    chunks = []
    for left,right,new in sorted(spans):
        if left < end:
            raise Rejected("overlapping_edits")
        chunks.extend((source[end:left],new))
        end = right
    result = "".join([*chunks,source[end:]])
    if result == source:
        raise Rejected("unchanged")
    try:
        size = len(result.encode())
    except UnicodeEncodeError:
        raise Rejected("invalid_utf8") from None
    if not 1 <= size <= MAX_SOURCE:
        raise Rejected("source_size")
    return dict(path=context["path"],base_sha256=context["base_sha256"],source=result)
