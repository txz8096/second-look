"""Which files a shell command changed, for collect.py.

Agents change code with their edit tools and with the shell: sed -i, a heredoc sent to a file, a short Python or Node
script. This reads the second kind from the logged command, without running it, so an edit counts the same either way.

Not read, because the command doesn't say which files changed: git apply, code generators and formatters, a script
kept in a file. cp and mv place a file that exists already, so they aren't an edit."""
import os
import re
import shlex

HINT = re.compile(r">|\btee\b|\s--?\w*i|write|open\(", re.I)      # a command with none of these changes no file here
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n(.*?)^[ \t]*\2\b", re.S | re.M)
PART = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^"'\\;|&\n])+""", re.S)
OPENING = re.compile(r"^[\s({!]*(?:(?:do|then|else|if|while)\s+)?")
WRAPPERS = {"sudo", "time", "command", "env", "xargs"}
REDIRECT = re.compile(r"^(?:1|&)?>>?\|?(.*)$", re.S)
IN_PLACE = {"sed": re.compile(r"^(-[nErsuz]*i|--in-place)"), "perl": re.compile(r"^-[pnlaw0-9]*i"), "ruby": re.compile(r"^-[pnlaw0-9]*i")}
SCRIPT = re.compile(r"^(python[\d.]*|node|bun|ruby)$")
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
FILE_NAME = re.compile(r"\.[A-Za-z]\w{0,9}$")
MEDIA = re.compile(r"\.(png|jpe?g|gif|webp|ico|pdf|mp[34]|wav|mov|webm|zip|gz|woff2?|ttf|log|csv|tsv|jsonl|sqlite|db)$", re.I)

# Inside a script: a call that writes, and the expression that says where. One level of brackets, on one line
ARG = r"((?:[^,()\n]|\([^()\n]{0,200}\)){1,300}?)"
TARGETS = (re.compile(r"\bopen\(\s*" + ARG + r"\s*,\s*(?:mode\s*=\s*)?['\"][wax]"),
           re.compile(r"\b(?:writeFileSync|writeFile|appendFileSync|appendFile)\(\s*" + ARG + r"\s*,"),
           re.compile(r"((?:\b[\w.]{1,80}|\b(?:pathlib\.)?Path\([^()\n]{1,200}\)|\([^()\n]{1,200}\)))\.(?:write_text|write_bytes|open(?=\(\s*['\"][wax]))\b"))
LITERAL = re.compile(r"""\b(f?)(?:"([^"\n]*)"|'([^'\n]*)'|`([^`\n]*)`)|(?<!\w)()(?:"([^"\n]*)"|'([^'\n]*)'|`([^`\n]*)`)|([A-Za-z_][\w.]*)""")
ASSIGN = re.compile(r"^[ \t]*(?:const |let |var )?(\w+)[ \t]*=[ \t]*([^=\n][^\n]{0,400})$", re.M)
LOOP = re.compile(r"\bfor[ \t]+(?:const )?(\w+)[ \t]+(?:in|of)[ \t]+([^\n]{1,400}?)(?::|\)(?!:)|$)", re.M)
PATH_WORDS = re.compile(r"^((pathlib\.)?Path|os\.path\.(join|expanduser|abspath)|path\.(join|resolve)|str)$")
WHOLE_PATH = re.compile(r"""(['"])([\w./~-]{0,200}\w\.(?:html?|s?css|[mc]?jsx?|tsx?|py|sh|json|toml|ya?ml|swift|go|rs|rb|java|kt|c|h|cpp|svg|vue|svelte|sql|php|mdx?|txt))\1""")
LONG_TEXT = re.compile(r"(\"\"\"|\'\'\').*?\1", re.S)


def located(path, folder):
    """A path from a log as an absolute one, read from the folder it was used in. None when the log doesn't settle it."""
    path = os.path.expanduser(path)
    if "$" in path or "`" in path or not (os.path.isabs(path) or folder):
        return None
    return os.path.normpath(os.path.join(folder or "/", path))


def expand(word, names):
    """The words a shell word stands for: more than one when it holds the variable of a for loop."""
    out = [word]
    for m in VARIABLE.finditer(word):
        values = names.get(m[1] or m[2])
        if values:
            out = [w.replace(m[0], v) for w in out for v in values][:50]
    return out


def script_values(expr, names):
    """The paths an expression in a script can be. A piece the script doesn't settle becomes "$"."""
    out, joiner = [""], "" if "+" in expr else "/"
    for m in LITERAL.finditer(expr):
        word = m[9]
        if word:
            if PATH_WORDS.match(word):
                continue
            values = names.get(word, ["$"])
        else:
            text = next((g for g in (*m.group(2, 3, 4), *m.group(6, 7, 8)) if g is not None), "")
            values = [text]
            for inner in re.findall(r"\$?\{(\w+)\}", text):
                values = [re.sub(r"\$?\{%s\}" % inner, lambda _: v, t) for t in values for v in names.get(inner, ["$"])]
            values = [re.sub(r"\$?\{[^{}]*\}", "$", v) if m[1] or m[4] is not None or m[8] is not None else v for v in values]
        out = [(a + joiner + b if a else b) for a in out for b in values][:50]
    return out


def script_writes(body):
    """The files a Python, Node or Ruby script writes, as the script names them. Text it holds, such as code it puts in
    another file, is never read as its own."""
    body = LONG_TEXT.sub("''", body)
    targets = [(m.start(1), m) for pattern in TARGETS for m in pattern.finditer(body)]
    if not targets:
        return []
    named, names, unsettled = [], {}, False
    steps = targets + [(m.start(), m) for pattern in (ASSIGN, LOOP) for m in pattern.finditer(body)]
    for _, m in sorted(steps, key=lambda s: s[0]):      # in order, so a name reused for the next file means that file
        if m.re in TARGETS:
            found = script_values(m[1], names)
            named += [v for v in found if FILE_NAME.search(v)]
            unsettled = unsettled or not all(FILE_NAME.search(v) for v in found)
            continue
        value = m[2].strip().rstrip(";")
        listed = re.match(r"""^(['"])([^'"\n]*)\1\.split\(\)$""", value)
        if listed:
            values = listed[2].split()
        elif m.re is LOOP and value in names:
            values = names[value]
        elif re.search(r"\bopen\(|read|\.replace\(|\.sub\(", value):
            values = None
        elif value[0] in "[(" and not value.startswith("(Path"):
            values = [t for _, t in re.findall(r"""(['"])([^'"\n]*)\1""", value)]
        else:
            values = script_values(value, names) if len(value) < 300 else None
        if values:
            names[m[1]] = values
    if unsettled:      # written through a function's argument, say: the files the script names are the best answer
        named += [m[2] for m in WHOLE_PATH.finditer(body)]
    return named


def in_place_files(tool, words):
    """The files sed -i, perl -pi or ruby -pi changed. The first plain word is the edit itself, unless -e carried it."""
    files, scripted, skip = [], False, False
    for w in words:
        if skip:
            skip = False
        elif w.startswith("-") and len(w) > 1:
            if re.match(r"^-\w*[ef]$", w) and not (tool == "sed" and w.startswith("-i")):
                scripted = skip = True
            elif w.startswith("--expression"):
                scripted = True
        elif w and not REDIRECT.match(w) and not re.match(r"^\d?[<>]", w):
            files.append(w)
    return files if scripted else files[1:]


def written(words, bodies, names):
    """The files one simple command changed, as it names them, or [None] when it changed files it doesn't name."""
    while words and (os.path.basename(words[0]) in WRAPPERS or words[:2] in (["uv", "run"], ["poetry", "run"])):
        piped = words[0] == "xargs"
        words = words[2 if words[0] in ("uv", "poetry") else 1:]
        while piped and words and os.path.basename(words[0]).lstrip("g") not in IN_PLACE:
            words = words[1:]
    if not words:
        return []
    tool, rest = os.path.basename(words[0]), words[1:]
    tool = "sed" if tool == "gsed" else tool
    if tool in IN_PLACE and any(IN_PLACE[tool].match(w) for w in rest):
        files = [f for w in in_place_files(tool, rest) for f in expand(w, names)]
        return [f if FILE_NAME.search(f) else None for f in files if FILE_NAME.search(f) or "$" in f] or ([None] if not files else [])
    if tool in ("cat", "echo", "printf", "tee"):
        files, wants = [], False
        for w in rest:
            m = REDIRECT.match(w)
            if wants or m and m[1]:
                files.append(w if wants else m[1])
            elif tool == "tee" and not m and not re.match(r"^(-|\d?[<>]|\0)", w):
                files.append(w)
            wants = bool(m and not m[1])
        return [f for w in files for f in expand(w, names) if FILE_NAME.search(f)]
    if SCRIPT.match(tool):
        inline = next((rest[i + 1] for i, w in enumerate(rest[:-1]) if w in ("-c", "-e", "-p", "--eval")), None)
        if inline is None and all(w == "-" or w.startswith(("-", "\0", ">", "2>")) for w in rest):
            inline = next((bodies[int(w.split("\0")[1])] for w in rest if w.startswith("\0")), None)
        return [f for w in script_writes(inline or "") for f in expand(w, names)]
    return []


def shell_parts(blob, folder):
    """The simple commands in one shell call, in order, each with the files it changed: (command, [(name, path)]).
    path is None when the log doesn't settle where the file is. Follows cd and variables set in the same call."""
    bodies = []

    def set_aside(m):
        bodies.append(m[4])
        return f" \0{len(bodies) - 1}\0 {m[3]}"

    parts, names = [], {"HOME": [os.path.expanduser("~")], "TMPDIR": ["/tmp"]}
    for part in PART.findall(HEREDOC.sub(set_aside, blob)):
        bare = OPENING.sub("", part)
        try:
            words = shlex.split(bare)
        except ValueError:
            words = bare.split()
        while words and re.match(r"\w+=", words[0]):
            name, value = words.pop(0).split("=", 1)
            names[name] = ["/tmp/made"] if "mktemp" in bare else expand(value, names)
        changed = []
        if words[:1] == ["for"] and words[2:3] == ["in"]:
            names[words[1]] = [v for w in words[3:] for v in expand(w, names)] or ["$"]
        elif words and words[0] in ("cd", "pushd"):
            folder = located(expand(words[1], names)[0], folder) if len(words) > 1 and words[1] != "-" else None
        else:
            for file in dict.fromkeys(written(words, bodies, names)):
                if file is None:
                    changed.append((os.path.basename(words[0]), None))
                elif not MEDIA.search(file):
                    changed.append((os.path.basename(file), located(file, folder)))
        parts.append((part, changed))
    return parts


def shell_writes(blob, folder=None):
    """Every file one shell call changed."""
    return [w for _, changed in shell_parts(blob, folder) for w in changed] if HINT.search(blob) else []
