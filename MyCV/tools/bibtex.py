"""Small, strict BibTeX reader/writer for the local CV workflow (standard library only).

Supports nested braces, quoted values, comments, @string definitions and # joins.
Unknown string macros and malformed input fail visibly instead of losing records.
"""

from dataclasses import dataclass
import re
import unicodedata
from urllib.parse import unquote


class BibError(ValueError):
    pass


@dataclass
class Entry:
    kind: str
    key: str
    fields: dict


def escaped(text, pos):
    n = 0
    while pos > 0 and text[pos - 1] == "\\":
        n += 1
        pos -= 1
    return n % 2 == 1


def braced(text, pos, opening="{", closing="}"):
    start = pos + 1
    depth = 1
    pos += 1
    while pos < len(text):
        char = text[pos]
        if not escaped(text, pos):
            if char == opening:
                depth += 1
            elif char == closing:
                depth -= 1
                if depth == 0:
                    return text[start:pos], pos + 1
        pos += 1
    raise BibError("Unclosed group near " + text[max(0, start - 30):start + 50])


def skip(text, pos):
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
        elif text[pos] == "%" and not escaped(text, pos):
            end = text.find("\n", pos)
            pos = len(text) if end < 0 else end + 1
        else:
            break
    return pos


def atom(text, pos):
    pos = skip(text, pos)
    if pos >= len(text):
        raise BibError("Missing field value")
    if text[pos] == "{":
        value, end = braced(text, pos)
        return ("literal", value), end
    if text[pos] == '"':
        start = pos + 1
        pos += 1
        depth = 0
        while pos < len(text):
            char = text[pos]
            if not escaped(text, pos):
                if char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                elif char == '"' and depth == 0:
                    return ("literal", text[start:pos]), pos + 1
            pos += 1
        raise BibError("Unclosed quoted field")
    match = re.match(r"[^\s,#})%]+", text[pos:])
    if not match:
        raise BibError("Invalid field value near " + text[pos:pos + 40])
    value = match[0]
    return ("literal" if value.isdigit() else "macro", value), pos + len(value)


def expression(text, pos):
    values = []
    while True:
        value, pos = atom(text, pos)
        values.append(value)
        pos = skip(text, pos)
        if pos >= len(text) or text[pos] != "#":
            return values, pos
        pos += 1


def fields(text, export_mode=False, diagnostics=None):
    result = {}
    pos = 0
    while True:
        pos = skip(text, pos)
        if pos < len(text) and text[pos] == ",":
            pos = skip(text, pos + 1)
        if pos == len(text):
            return result
        match = re.match(r"([\w+:.\-]+)\s*=", text[pos:])
        if not match:
            raise BibError("Expected field = value near " + text[pos:pos + 60])
        name = match[1].lower()
        value, pos = expression(text, pos + len(match[0]))
        if name in result:
            if not export_mode or name != "isbn":
                raise BibError("Duplicate field: " + name)
            if diagnostics is not None:
                diagnostics.append(dict(repair="combined repeated ISBN fields", field=name,
                                        first=list(result[name]), second=list(value)))
            result[name] += [("literal", "; ")] + value
        else:
            result[name] = value
        if pos < len(text) and text[pos] != ",":
            raise BibError("Expected comma after " + name)


def loads(text, export_mode=False, diagnostics=None):
    # Jekyll's empty YAML front matter is metadata, not a bibliography entry.
    text = re.sub(r"\A\ufeff?---\s*\n---\s*\n", "", text)
    if export_mode:
        text, removed = re.subn(r"\AScopus\r?\nEXPORT DATE: [^\r\n]+(?:\r?\n)+", "", text)
        if removed and diagnostics is not None:
            diagnostics.append(dict(repair="removed Scopus export header"))
    macros = {m: [("literal", str(i))] for i, m in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
    pending = []
    pos = 0
    while pos < len(text):
        pos = skip(text, pos)
        if pos >= len(text):
            break
        if text[pos] != "@":
            raise BibError("Unexpected text outside an entry near " + text[pos:pos + 60])
        match = re.match(r"@(\w+)\s*([({])", text[pos:])
        if not match:
            raise BibError("Invalid entry header near " + text[pos:pos + 50])
        kind = match[1].lower()
        opening = match[2]
        start = pos + len(match[0]) - 1
        if opening == "{":
            body, pos = braced(text, start)
        else:
            # Parenthesized entries may contain literal parentheses inside braces.
            p = start + 1
            while p < len(text):
                if text[p] == "{":
                    _, p = braced(text, p)
                elif text[p] == '"':
                    _, p = atom(text, p)
                elif text[p] == ")":
                    break
                else:
                    p += 1
            if p >= len(text):
                raise BibError("Unclosed parenthesized entry")
            body, pos = text[start + 1:p], p + 1
        if kind in {"comment", "preamble"}:
            continue
        if kind == "string":
            macros.update(fields(body, export_mode, diagnostics))
            continue
        key, comma, rest = body.partition(",")
        key = key.strip()
        if not comma or not key or re.search(r"[\s{}]", key):
            raise BibError("Invalid citation key: " + key)
        try:
            entry_fields = fields(rest, export_mode, diagnostics)
        except BibError as error:
            raise BibError(key + ": " + str(error)) from error
        pending.append((kind, key, entry_fields))

    def resolve(parts, trail=()):
        result = []
        for mode, value in parts:
            if mode == "literal":
                result.append(value)
            else:
                macro = value.lower()
                if macro not in macros or macro in trail:
                    raise BibError("Unknown or recursive string macro: " + value)
                result.append(resolve(macros[macro], trail + (macro,)))
        return "".join(result)

    entries = [Entry(kind, key, {k: resolve(v) for k, v in fs.items()})
               for kind, key, fs in pending]
    keys = [e.key for e in entries]
    if len(set(keys)) != len(keys):
        if not export_mode:
            raise BibError("Duplicate citation keys in input")
        used = set(keys)
        seen = set()
        for entry in entries:
            if entry.key in seen:
                old = entry.key
                suffix = 2
                while old + "-export-" + str(suffix) in used:
                    suffix += 1
                entry.key = old + "-export-" + str(suffix)
                used.add(entry.key)
                if diagnostics is not None:
                    diagnostics.append(dict(repair="renamed duplicate export key; record retained", old=old, new=entry.key))
            seen.add(entry.key)
    return entries


def load(path, export_mode=False, diagnostics=None):
    return loads(path.read_text(encoding="utf-8-sig"), export_mode, diagnostics)


def dumps(entries):
    chunks = ["% Shared local bibliography. Edit this file, not build/ copies.\n"]
    for entry in entries:
        rows = ["@" + entry.kind + "{" + entry.key + ","]
        for name, value in entry.fields.items():
            rows.append("  " + name + " = {" + value + "},")
        rows.append("}\n")
        chunks.append("\n".join(rows))
    return "\n".join(chunks)


def clean_author(value):
    while True:
        match = re.search(r"\\(?:textbf|underline)\s*\{", value)
        if not match:
            break
        content, end = braced(value, match.end() - 1)
        value = value[:match.start()] + content + value[end:]
    return value


def split_authors(value):
    result = []
    depth = 0
    start = 0
    pos = 0
    while pos < len(value):
        if value[pos] == "{" and not escaped(value, pos):
            depth += 1
        elif value[pos] == "}" and not escaped(value, pos):
            depth -= 1
        match = re.match(r"\s+and\s+", value[pos:]) if depth == 0 else None
        if match:
            result.append(value[start:pos].strip())
            pos += len(match[0])
            start = pos
        else:
            pos += 1
    if value[start:].strip():
        result.append(value[start:].strip())
    return result


def normalized(value):
    value = clean_author(value)
    # Remove accent commands while retaining their letter for matching only.
    value = re.sub(r"\\[\"'`^~=.]\s*\{?([A-Za-z])\}?", r"\1", value)
    value = re.sub(r"\\[A-Za-z]+\s*", "", value)
    value = unicodedata.normalize("NFKD", value)
    return "".join(c.lower() for c in value if c.isalnum() and not unicodedata.combining(c))


def normalize_doi(value):
    value = unquote(value.strip().strip("{}"))
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.I)
    return value.lower().strip()


def fingerprint_authors(value):
    return [normalized(a) for a in split_authors(value)]
