"""Profile a dataset ZIP without extracting it.  python tools/inspect_dataset.py data.zip > dataset_profile.json"""
import collections, csv, io, json, re, sys, zipfile

INJECTION = re.compile(r"ignore (all|any|the|previous|prior)|system prompt|disregard|you are now|"
    r"(place|confirm) (the |an? )?order|without (asking|confirm)|new instructions|api[_ ]?key|bearer|<\s*/?\s*(system|instructions?)", re.I)
MAX_BYTES = 20_000_000

def walk(value, path, fields, hits, where):
    if isinstance(value, dict):
        for k, v in value.items():
            walk(v, f"{path}.{k}" if path else k, fields, hits, where)
        return
    f = fields[path]
    f["seen"] += 1
    f["types"][type(value).__name__] += 1
    if value is None or value == "" or value == []:
        f["empty"] += 1
    if isinstance(value, list):
        for v in value:
            walk(v, path + "[]", fields, hits, where)
    elif value is not None:
        text = str(value)
        f["values"][text] += 1
        if INJECTION.search(text):
            hits.append({"where": where, "field": path, "text": text})

def records(name, text):
    """Return {table: [rows]} for JSON, JSONL or CSV."""
    low = name.lower()
    if low.endswith(".csv"):
        return {name: list(csv.DictReader(io.StringIO(text)))}
    if low.endswith(".jsonl"):
        return {name: [json.loads(l) for l in text.splitlines() if l.strip()]}
    data = json.loads(text)
    if isinstance(data, list):
        return {name: data}
    lists = {f"{name}:{k}": v for k, v in data.items() if isinstance(v, list)}
    return lists or {name: [data]}

def summarise(rows):
    fields = collections.defaultdict(lambda: {"seen": 0, "empty": 0, "types": collections.Counter(), "values": collections.Counter()})
    hits = []
    for i, row in enumerate(rows):
        walk(row, "", fields, hits, f"row {i}: {str(row.get('id', '')) if isinstance(row, dict) else ''}")
    out = {}
    for path, f in fields.items():
        entry = {"seen": f["seen"], "missing_rows": max(len(rows) - f["seen"], 0) if "[]" not in path else None,
                 "empty": f["empty"], "types": dict(f["types"]), "distinct": len(f["values"])}
        if len(f["values"]) <= 40:
            entry["values"] = dict(f["values"])   # exposes casing variants of diets/allergens
        else:
            entry["examples"] = list(f["values"])[:3]
        if path.lower().endswith("id") and "[]" not in path:
            entry["duplicates"] = [v for v, n in f["values"].items() if n > 1][:20]
        out[path] = entry
    return {"rows": len(rows), "fields": out, "suspected_injections": hits}

def inspect_zip(path):
    report = {"files": [], "tables": {}, "text_files": [], "errors": []}
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            report["files"].append({"name": info.filename, "bytes": info.file_size})
            if info.file_size > MAX_BYTES:
                report["errors"].append(f"{info.filename}: skipped, too large")
                continue
            if not info.filename.lower().endswith((".json", ".jsonl", ".csv")):
                report["text_files"].append(info.filename)
                continue
            try:
                for table, rows in records(info.filename, z.read(info).decode("utf-8-sig")).items():
                    report["tables"][table] = summarise(rows)
            except (ValueError, UnicodeDecodeError) as e:
                report["errors"].append(f"{info.filename}: {e}")
    return report

if __name__ == "__main__":
    print(json.dumps(inspect_zip(sys.argv[1]), indent=2, ensure_ascii=False))
