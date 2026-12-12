"""Sync the applet's blurbs from Emma's Google Doc (Tab 2).

1. Paste Tab 2's text (blurbs only, no Photos/Sources lines needed) into content/doc-tab2.txt.
2. python3 content/sync.py
   -> updates content/blurbs.json, the SRC/SECTIONS/CREDITS block in index.html,
      and the doc version (Mirror process and findings.md).
Photos stay as they are in blurbs.json. Sources lines are matched by title to blurbs.json sources (add new ones there with their URL).
The lines "What we did" / "The originals" / "What we learned" become section labels.
"""
import json, re, pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
MD = pathlib.Path.home() / "Desktop/Claude/school/online-docs/ARCHLGY151/Mirror process and findings.md"

data = json.loads((HERE / "blurbs.json").read_text())
text = (HERE / "doc-tab2.txt").read_text()

def split_para(p):
    """'Heading. Body [footnotes: Tactic: A, Tactic: B]' -> [heading, body, [A, B]]"""
    tags = []
    m = re.search(r"\s*\[footnotes:\s*(.*)\]\s*$", p)
    if m:
        p = p[:m.start()]
        tags = [t.strip().rstrip(",").strip() for t in re.split(r",?\s*Tactic:\s*", m.group(1)) if t.strip()]
    h, body = re.match(r"(.+?)\.\s+(.*)", p, re.S).groups()
    return [h.strip(), body.strip(), tags]

paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
key_by_title = {s["title"].lower(): k for k, s in data["sections"].items()}
cur = None
new_blocks = {k: [] for k in data["sections"]}
credits = None
for p in paras:
    m = re.match(r"\d+\.\s+(.*)$", p)
    if m:
        cur = key_by_title[m.group(1).strip().lower()]
        continue
    if p.startswith("Sources:"):
        by_title = {v[0].lower(): k for k, v in data["sources"].items()}
        keys = []
        for lab in p[len("Sources:"):].split("·"):
            lab = re.sub(r"\)\)$", ")", lab.strip()).lower()
            assert lab in by_title, f"unknown source label: {lab} (add it to blurbs.json sources)"
            keys.append(by_title[lab])
        data["sections"][cur]["sources"] = keys
        continue
    if p.startswith("Photos:"):
        continue
    if p in ("What we did", "The originals", "What we learned"):
        new_blocks[cur].append(["#", p, []])
        continue
    if p.startswith("Made with."):
        credits = p[len("Made with."):].strip()
        cur = None
        continue
    new_blocks[cur].append(split_para(p))

ORDER = ["The originals", "What we did", "What we learned"]
used = set()
for k, blocks in new_blocks.items():
    assert blocks, f"no text found for {k}"
    # regroup sections in ORDER (blocks before any label stay first)
    groups, head = {}, []
    curg = None
    for bl in blocks:
        if bl[0] == "#":
            curg = bl[1]; groups[curg] = [bl]
        elif curg: groups[curg].append(bl)
        else: head.append(bl)
    blocks = head + [bl for lab in ORDER if lab in groups for bl in groups[lab]]
    for bl in blocks:   # attach photos by paragraph heading
        if bl[0] != "#":
            ph = data.get("block_photos", {}).get(bl[0], [])
            for f, _ in ph:
                assert f not in used, f"photo used twice: {f}"; used.add(f)
            bl.append(ph)
    data["sections"][k]["blocks"] = blocks
if credits:
    data["credits"] = credits

(HERE / "blurbs.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

# ---- index.html: replace the generated content block ----
html = (ROOT / "index.html").read_text()
start = html.index("const SRC = {")
end = html.index("// ---------- scene ----------")
gen = ("const SRC = " + json.dumps(data["sources"], indent=1, ensure_ascii=False) + ";\n"
       "const SECTIONS = " + json.dumps(data["sections"], indent=1, ensure_ascii=False) + ";\n"
       "const CREDITS = " + json.dumps(data.get("credits", ""), ensure_ascii=False) + ";\n\n")
html = html[:start] + gen + html[end:]
(ROOT / "index.html").write_text(html)

# ---- markdown doc version ----
out = ["# Mirror applet blurbs", ""]
for i, k in enumerate(data["order"], 1):
    s = data["sections"][k]
    out += [f"## {i}. {s['title']}", ""]
    for h, body, tags, *_ in s["blocks"]:
        if h == "#":
            out += [f"### {body}", ""]
            continue
        out += [f"**{h}.** {body}" + (f" *(Tactics: {'; '.join(tags)})*" if tags else ""), ""]
    out += ["Sources: " + " · ".join(data["sources"][x][0] for x in s["sources"]), ""]
if data.get("credits"):
    out += ["## Made with", "", data["credits"], ""]
MD.write_text("\n".join(out))
print("synced:", {k: len(v) for k, v in new_blocks.items()}, "credits:", bool(credits))
