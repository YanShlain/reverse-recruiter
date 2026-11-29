import json
from pathlib import Path

rows = json.loads(Path("scripts/search_result.json").read_text(encoding="utf-8"))
print(f"count={len(rows)}")
for r in rows[:10]:
    print(
        f"{r.get('company', '')[:28]:28} | "
        f"{r.get('position', '')[:42]:42} | "
        f"{r.get('location', '')[:28]:28} | "
        f"{r.get('published', '')} | "
        f"score={r.get('match_score')}"
    )
