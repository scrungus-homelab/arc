"""Pure reconciliation. Inputs come from trusted readers, never from a tenant."""
from dataclasses import dataclass, fields, replace
from hashlib import sha256
import re
from uuid import UUID


@dataclass(frozen=True)
class Account:
    uid: str
    entitled: bool
    profile: bool = False
    suspended: bool = False
    github: int | None = None  # verified numeric id only
    subject: str | None = None  # verified ARC issuer, audience and directory join
    admin: bool = False


@dataclass(frozen=True)
class Binding:
    uid: str
    stack: str
    subject: str | None = None
    github: int | None = None
    active: bool = False
    generation: int = 1


@dataclass(frozen=True)
class Observed:
    stack: str
    uid: str | None  # None means unmanaged or ambiguous
    running: bool = False
    ready: bool = False  # includes isolation and upstream checks
    routed: bool = False
    branch: bool = False
    grant: int | None = None  # only ARC-managed membership or pending invitation
    conflict: bool = False  # e.g. UID mismatch on any owned resource


@dataclass(frozen=True)
class Step:
    stack: str
    generation: int
    action: str
    reason: str
    requires: tuple[str, ...] = ()

    @property
    def key(self):
        return f"{self.stack}/{self.generation}/{self.action}"


@dataclass(frozen=True)
class Plan:
    bindings: tuple[Binding, ...]
    steps: tuple[Step, ...]
    blocked: tuple[tuple[str, str], ...]


def validate(row):
    if hasattr(row, "uid") and row.uid is not None and str(UUID(row.uid)) != row.uid:
        raise ValueError("non-canonical directory id")
    if not isinstance(row, Observed) and row.uid is None:
        raise ValueError("missing directory id")
    if hasattr(row, "stack") and not re.fullmatch("[a-z][a-z0-9]{0,23}", row.stack):
        raise ValueError("invalid stack")
    for field in fields(row):
        value = getattr(row, field.name)
        if field.type is bool and type(value) is not bool:
            raise ValueError("expected boolean")
        if field.name in ("github", "grant", "generation") and (
            value is not None or field.name == "generation"
        ) and (type(value) is not int or value <= 0):
            raise ValueError("expected positive integer")
        if field.name == "subject" and value is not None and (
            not isinstance(value, str) or not value.strip() or value.strip() != value
        ):
            raise ValueError("invalid subject")


def index(rows, attr):
    result = {}
    for row in rows:
        validate(row)
        key = getattr(row, attr)
        if key in result:
            raise ValueError("duplicate " + attr)
        result[key] = row
    return result


def plan(owner, accounts, registry, observed, *, complete, source_enabled=False):
    """Reserve durable IDs and order proposed writes. Never infer ownership from a name."""
    validate(owner)
    if not owner.subject or owner.stack != "owner":
        raise ValueError("pin the owner first")
    saved = index(registry, "uid")
    index([owner, *saved.values()], "stack")
    if owner.uid in saved:
        raise ValueError("owner cannot be a tenant")
    if complete is not True:
        return Plan(tuple(saved.values()), (), (("*", "incomplete inventory"),))
    people = index(accounts, "uid")
    actual = index(observed, "stack")
    steps, blocked = [], []
    reserved = {owner.stack, *(r.stack for r in saved.values())}
    for attr in ("subject", "github"):
        seen = {}
        for row in [owner, *saved.values(), *people.values()]:
            key = getattr(row, attr)
            if key is not None and seen.setdefault(key, row.uid) != row.uid:
                raise ValueError("crossed " + attr)
    admin = people.pop(owner.uid, None)
    if not admin or not admin.admin or not admin.entitled or admin.suspended or (
        admin.subject and admin.subject != owner.subject
    ):
        blocked.append(("owner", "operator review required"))
    for uid in sorted(saved.keys() | people.keys()):
        person = people.get(uid)
        active = bool(person and person.entitled and not person.suspended and not person.admin)
        old = saved.get(uid)
        if person and person.admin:
            blocked.append((uid, "unexpected admin"))
        if not old and not active:
            continue
        stack = old.stack if old else "u" + sha256(uid.encode()).hexdigest()[:19]
        state = actual.get(stack)
        if not old and (stack in reserved or state):
            blocked.append((stack, "refuse adoption"))
            continue
        if state and (state.uid != uid or state.conflict):
            blocked.append((stack, "ownership mismatch"))
            continue
        reserved.add(stack)
        state = state or Observed(stack, uid)
        binding = old or Binding(uid, stack)
        subject = binding.subject
        if active and person.subject:
            if subject and subject != person.subject:
                blocked.append((stack, "subject changed"))
                active = False
            else:
                subject = person.subject
        github = person.github if active and person.profile else None
        current = replace(binding, active=active, subject=subject, github=github)
        if old and old != current:
            current = replace(current, generation=old.generation + 1)
        saved[uid] = current

        def add(action, reason, *deps):
            step = Step(stack, current.generation, action, reason, tuple(deps))
            steps.append(step)
            return step.key

        # Execute only after the registry commit and a fresh generation check.
        gates = []
        if state.routed and not (active and subject and state.ready and state.running):
            gates.append(add("withdraw", "revoke sessions and close streams"))
        if state.grant and state.grant != github:
            add("revoke", "withdraw previous managed source grant", *gates)
        if not active:
            if state.running:
                drain = add("drain", "stop dispatch and settle jobs", *gates)
                add("suspend", "retain profile, database and branch", drain)
            continue
        if not state.running:
            add("prepare", "ensure isolated stack at approved pins", *gates)
        if not subject:
            blocked.append((stack, "await verified ARC login"))
        elif state.ready and state.running and not state.routed:
            add("publish", "verified healthy destination")
        if person.profile:
            if not github:
                blocked.append((stack, "await GitHub link"))
            elif source_enabled is not True:
                blocked.append((stack, "source isolation gate closed"))
            elif not state.branch:
                add("branch", "create once at approved revision")
            elif not state.grant:
                add("grant", "verified personal branch access")
    for key in sorted(actual.keys() - reserved):
        blocked.append((key, "unregistered resources"))
    return Plan(tuple(saved[k] for k in sorted(saved)), tuple(steps), tuple(blocked))
