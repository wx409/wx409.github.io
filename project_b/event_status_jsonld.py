"""Safely normalize only ended MusicEvent/Event JSON-LD, without inventing a Schema status."""
import re
import json

LD_RE = re.compile(r'(<script\b[^>]*\btype\s*=\s*["\']application/ld\+json["\'][^>]*>)(.*?)(</script\s*>)', re.I | re.S)
LEGACY_BAD = re.compile(r'(?m)^([ \t]*)""eventStatus"(?=\s*:\s*"https://schema.org/EventEnded")')
ENDED = "https://schema.org/EventEnded"  # invalid historical value; remove, never emit
SCHEDULED = "https://schema.org/EventScheduled"

def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON-LD key: " + key)
        result[key] = value
    return result

def iter_dicts(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from iter_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_dicts(child)

def repair_completed_event_status(html, *, transitioned=False):
    """Remove invalid legacy EventEnded; omit Scheduled only on a status transition.
    Already-ended pages with valid EventScheduled stay byte-identical. Canceled,
    postponed, rescheduled and moved-online values, all offers and dates stay intact.
    Unexpected malformed JSON-LD raises; caller must not write a partial repair.
    """
    count = 0
    def patch(match):
        nonlocal count
        original = match.group(2)
        fixed = LEGACY_BAD.sub(r'\1"eventStatus"', original)
        obj = json.loads(fixed, object_pairs_hook=no_duplicate_keys)
        removed = 0
        for node in iter_dicts(obj):
            typ = node.get("@type")
            types = typ if isinstance(typ,list) else [typ]
            if not any(t in ("Event","MusicEvent","https://schema.org/Event","https://schema.org/MusicEvent") for t in types):
                continue
            status = node.get("eventStatus")
            if status == ENDED or (transitioned and status == SCHEDULED):
                del node["eventStatus"]
                removed += 1
        if fixed != original and not removed:
            raise ValueError("legacy duplicate quote found outside a supported ended Event")
        if not removed:
            return match.group(0)
        count += removed
        # Preserve exact text around the block; reserialize only structurally updated JSON-LD.
        # JSON cannot include a literal closing script tag safely.
        serialized = json.dumps(obj,ensure_ascii=False,indent=2).replace("</","<\\/")
        return match.group(1) + "\n" + serialized + "\n" + match.group(3)
    return LD_RE.sub(patch,html), count
