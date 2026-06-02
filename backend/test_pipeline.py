"""End-to-End-Smoke-Test des Orchestrators (ohne Server)."""
import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(__file__))

from app.config import Config
from app.pipeline import orchestrator


def main(path):
    cfg = Config(work_dir=tempfile.mkdtemp(prefix="d2e_test_"))
    token = "testtoken"
    os.makedirs(os.path.join(cfg.work_dir, token), exist_ok=True)
    sections_seen = set()
    diff_report = None
    for ev in orchestrator.run(path, token, cfg):
        t = ev.get("type")
        if t == "stage":
            print(f"  [stage] {ev['stage']:<26} {ev.get('status')}")
        elif t == "classified":
            print(f"  [classified] {ev['jobs']}")
        elif t == "section":
            sections_seen.add(ev["section"])
            if ev["section"] == 2:
                print("  [markdown]\n" + "\n".join(
                    "    " + l for l in ev["data"]["markdown"].splitlines()[:6]))
        elif t == "diff":
            diff_report = ev["data"]
            print(f"  [diff] global_ssim={diff_report['global_ssim']} "
                  f"accepted={diff_report['accepted']} "
                  f"unsure={diff_report['unsure_count']}/{diff_report['total_regions']}")
        elif t == "error":
            print("  [ERROR]", ev["message"])
        elif t == "done":
            print("  [done]")
    print("\nSektionen gesehen:", sorted(sections_seen))
    assert sections_seen >= {1, 2, 3}, "Nicht alle Sektionen erzeugt!"
    print("OK")


if __name__ == "__main__":
    main(sys.argv[1])
