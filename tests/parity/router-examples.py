"""Replay the catalog's quoted examples with the default router, offline."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
PLUGINS = Path(__file__).resolve().parents[2] / "plugins"
sys.path.insert(0, str(PLUGINS / "skill-router/references/scripts/routing"))

import build_index
import route
import text_tokens


def main() -> None:
    """Use the real parser, index and ranking functions without invoking hooks."""
    skills = {}
    examples = []
    for path in sorted(PLUGINS.glob("*/skills/*/SKILL.md")):
        root = path.parents[2]
        qn = f"{root.name}:{path.parent.name}"
        skill = build_index._extract_skill_record(path, root, qn, root.name, "fixture", "user")
        assert skill and qn not in skills, qn
        skills[qn] = skill
        positive, _ = text_tokens.split_description(skill["description"])
        examples.extend((qn, prompt) for prompt in text_tokens.quoted_phrases(positive))
    assert examples
    index = build_index.build_inverted_index(list(skills.values()))
    defaults = route.DEFAULT_CONFIG
    limit = defaults["candidate_filter"]["max_candidates_per_route"]
    results = Counter()
    for name, prompt in examples:
        five = route.extract_5w1h(prompt)
        candidates = route.select_candidates(five, index, skills, limit)
        ranks = [(skill["qualified_name"], route.score_skill(five, skill, [], defaults["weights"])[0])
                 for skill in candidates]
        ranks.sort(key=lambda row: -row[1])
        if not ranks:
            outcome = "no_candidates"
        elif ranks[0][0] != name:
            outcome = "other_first"
        elif ranks[0][1] < defaults["thresholds"]["mid_score"]:
            outcome = "below_mid"
        elif len(ranks) > 1 and ranks[0][1] == ranks[1][1]:
            outcome = "tie"
        else:
            outcome = "first"
        results[outcome] += 1
        if outcome != "first":
            print(name, prompt, outcome, ranks[:2])
    print(json.dumps({"skills": len(skills), "examples": len(examples), **results}))
    if results["first"] != len(examples):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
