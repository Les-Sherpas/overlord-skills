// `bun test scripts/`: the repository check's pure parts, and its run over a scratch repository.
import { afterEach, describe, expect, test as it } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { bumpProblem, frontmatter, listedSkills, main, pluginVersion, skillProblems } from "./check-skills.ts";

let dir = "";
afterEach(() => rmSync(dir, { force: true, recursive: true }));

function repo(skills: Record<string, string>, readme: string, version = "1.0.0"): string {
  dir = mkdtempSync(join(tmpdir(), "check-skills-"));
  for (const [name, text] of Object.entries(skills)) {
    mkdirSync(join(dir, "skills", name), { recursive: true });
    writeFileSync(join(dir, "skills", name, "SKILL.md"), text);
  }
  writeFileSync(join(dir, "README.md"), readme);
  mkdirSync(join(dir, ".omp-plugin"));
  writeFileSync(
    join(dir, ".omp-plugin/marketplace.json"),
    JSON.stringify({ plugins: [{ name: "p", source: "./", version }] }),
  );
  return dir;
}

const good = (name: string) => `---\nname: ${name}\ndescription: Does ${name}.\n---\nbody\n`;

describe("a SKILL.md's frontmatter", () => {
  it("reads plain, quoted and folded values", () => {
    expect(frontmatter("---\nname: a\ndescription: plain one\n---\n")).toEqual({
      description: "plain one",
      name: "a",
    });
    expect(frontmatter('---\nname: a\ndescription: "quoted"\n---\n')?.description).toBe("quoted");
    expect(
      frontmatter("---\nname: a\ndescription: >-\n  first line\n  second line\ncompat: x\n---\n")
        ?.description,
    ).toBe("first line second line");
    expect(frontmatter("no block")).toBeNull();
  });
});

describe("the skills of a repository", () => {
  const readme = "| Skill | x |\n|---|---|\n| `alpha` | one |\n| `beta` | two |\n";

  it("pass when each has its name, a description and a README row", () => {
    expect(listedSkills(readme)).toEqual(["alpha", "beta"]);
    expect(skillProblems(repo({ alpha: good("alpha"), beta: good("beta") }, readme))).toEqual([]);
  });

  it("name a wrong name, a missing description, no frontmatter and the README's gaps", () => {
    const root = repo(
      { alpha: good("other"), beta: "---\nname: beta\n---\n", gamma: "plain" },
      "| `alpha` | one |\n| `ghost` | none |\n",
    );
    expect(skillProblems(root)).toEqual([
      'skills/alpha/SKILL.md: name is "other", the directory is "alpha"',
      "skills/beta/SKILL.md: no description",
      "skills/gamma/SKILL.md: no frontmatter block",
      "README.md: does not list beta",
      "README.md: does not list gamma",
      "README.md: lists ghost, which has no directory under skills/",
    ]);
  });
});

describe("the plugin version", () => {
  it("must be x.y.z and must change with a skill file", () => {
    expect(pluginVersion('{"plugins":[{"source":"./","version":"1.2.3"}]}')).toBe("1.2.3");
    expect(() => pluginVersion('{"plugins":[{"source":"./"}]}')).toThrow();
    expect(() => pluginVersion('{"plugins":[{"source":"./","version":"v1"}]}')).toThrow();
    expect(bumpProblem(["skills/a/SKILL.md"], "1.0.0", "1.0.0")).toContain("bump it");
    expect(bumpProblem(["skills/a/SKILL.md"], "1.0.0", "1.0.1")).toBeNull();
    expect(bumpProblem(["README.md"], "1.0.0", "1.0.0")).toBeNull();
  });

  it("ignores linked plugins and needs exactly one local one", () => {
    const linked = { name: "l", source: { repo: "o/r", source: "github" }, version: "bad" };
    expect(pluginVersion(JSON.stringify({ plugins: [linked, { source: "./", version: "2.0.0" }] }))).toBe("2.0.0");
    expect(() => pluginVersion(JSON.stringify({ plugins: [linked] }))).toThrow("0 local plugins");
    expect(() =>
      pluginVersion(JSON.stringify({ plugins: [{ source: "./", version: "1.0.0" }, { source: "./b", version: "1.0.0" }] })),
    ).toThrow("2 local plugins");
  });

  it("main exits 1 for a bad repository and 0 for a good one", () => {
    expect(main([], repo({ alpha: good("alpha") }, "| `alpha` | one |\n"))).toBe(0);
    expect(main([], repo({ alpha: good("beta") }, "| `alpha` | one |\n"))).toBe(1);
  });
});
