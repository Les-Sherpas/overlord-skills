[doc("The repository check: each skill's frontmatter, the README's list, the plugin version; --base <ref> also requires a version bump when a skill file changed")]
check *args:
    bun test scripts/check-skills.test.ts
    bun scripts/check-skills.ts {{args}}

# The scrub proof over every file under skills/: no map original, token, real e-mail or home path, and the scrub
# script's own tests. The map stays out of git (scripts/eval-scrub.ts); without it only the built-in classes are
# checked, and the script says so.
[doc("The scrub check over skills/ and its own tests")]
scrub-test:
    bun scripts/eval-scrub.ts --check $(git ls-files skills ':!skills/*/SKILL.md')
    bun test scripts/
