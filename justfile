[doc("The repository check: each skill's frontmatter, the README's list, the plugin version; --base <ref> also requires a version bump when a skill file changed")]
check *args:
    bun test scripts/check-skills.test.ts
    bun scripts/check-skills.ts {{args}}

inspect := "inspect-ai>=0.3,<0.4"

# The eval tooling's own tests with no model call (`test_*.py`: the harness, analysis, judge, merge and runner), then
# the scrub proof over every file under skills/: no map original, token, real e-mail or home path, and the scrub
# script's own tests. The map stays out of git (scripts/eval-scrub.ts); without it only the built-in classes are
# checked, and the script says so.
[doc("The eval tooling's tests (no model call), then the scrub check over skills/ and its own tests")]
evals-test:
    cd skills/workspace-create/evals && uv run -q --with '{{inspect}}' python -B -m unittest discover -p 'test_*.py'
    bun scripts/eval-scrub.ts --check $(git ls-files skills ':!skills/*/SKILL.md' ':!skills/workspace-create/evals/mine_cases.py')
    bun test scripts/

# One ratchet round of the lead skill against OpenRouter (OPENROUTER_API_KEY exported): `just evals-run r7`.
# A baseline tests another ref's SKILL.md on the same cases and harness: `just evals-run r7-main 2 origin/main`.
evals-run round reps="2" ref="" connections="8":
    cd skills/workspace-create/evals && uv run -q --with '{{inspect}}' --with openai python -B ratchet_run.py \
      --out {{ quote(env('OVERLORD_ROOT', env('HOME') / ".local/share/overlord") / "ratchet/overlord-lead" / round) }} \
      --reps {{reps}} --cases ratchet-cases-60.json \
      --max-connections {{connections}} {{ if ref != "" { "--ref " + ref } else { "" } }}
