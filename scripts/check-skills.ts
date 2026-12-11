/**
 * `bun scripts/check-skills.ts [--base <ref>]`: the repository's check. Each `skills/<name>/SKILL.md` has a frontmatter
 * whose `name` is its directory and whose `description` is not empty; the README lists exactly the skills there are;
 * `.omp-plugin/marketplace.json` names exactly one local plugin (a string `source`; the others are links to a
 * repository) with a x.y.z `version`; and, with `--base <ref>`, a change to any file
 * under `skills/` since that ref comes with a different `version` (omp caches a plugin by it: without a bump
 * `omp plugin upgrade` finds nothing new). Exits 1 naming each problem.
 */
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import process from "node:process";

const MARKETPLACE = ".omp-plugin/marketplace.json";

/** The `name` and `description` of a SKILL.md's frontmatter; null for a file with no frontmatter block. */
export function frontmatter(text: string): { name: string; description: string } | null {
  const block = /^---\r?\n([\s\S]*?)\r?\n---/u.exec(text)?.[1];
  if (block === undefined) {
    return null;
  }
  const lines = block.split(/\r?\n/u);
  const field = (key: string): string => {
    const at = lines.findIndex((l) => l.startsWith(`${key}:`));
    if (at < 0) {
      return "";
    }
    const value = (lines[at] ?? "").slice(key.length + 1).trim();
    if (!/^[>|][+-]?$/u.test(value)) {
      return value.replace(/^(["'])([\s\S]*)\1$/u, "$2").trim();
    }
    const folded: string[] = [];
    for (const l of lines.slice(at + 1)) {
      if (l.trim() !== "" && !/^\s/u.test(l)) {
        break;
      }
      folded.push(l.trim());
    }
    return folded.join(" ").trim();
  };
  return { description: field("description"), name: field("name") };
}

/** The skill names the README's table lists: the first backticked word of each row. */
export function listedSkills(readme: string): string[] {
  return [...readme.matchAll(/^\|\s*`([a-z0-9-]+)`\s*\|/gmu)].map((m) => m[1] ?? "");
}

/** What is wrong with the skills under `root`, one line each. */
export function skillProblems(root: string): string[] {
  const problems: string[] = [];
  const skillsDir = join(root, "skills");
  const names = readdirSync(skillsDir, { withFileTypes: true })
    .filter((e) => e.isDirectory())
    .map((e) => e.name)
    .sort();
  for (const name of names) {
    const file = join(skillsDir, name, "SKILL.md");
    if (!existsSync(file)) {
      problems.push(`skills/${name}: no SKILL.md`);
      continue;
    }
    const front = frontmatter(readFileSync(file, "utf8"));
    if (front === null) {
      problems.push(`skills/${name}/SKILL.md: no frontmatter block`);
      continue;
    }
    if (front.name !== name) {
      problems.push(`skills/${name}/SKILL.md: name is "${front.name}", the directory is "${name}"`);
    }
    if (front.description === "") {
      problems.push(`skills/${name}/SKILL.md: no description`);
    }
  }
  const listed = listedSkills(readFileSync(join(root, "README.md"), "utf8"));
  for (const name of names.filter((n) => !listed.includes(n))) {
    problems.push(`README.md: does not list ${name}`);
  }
  for (const name of listed.filter((n) => !names.includes(n))) {
    problems.push(`README.md: lists ${name}, which has no directory under skills/`);
  }
  return problems;
}

/** The version of the one local plugin (string `source`) of a marketplace.json text; throws when there is not exactly one or it has no x.y.z version. Linked plugins (object `source`) are not checked. */
export function pluginVersion(json: string): string {
  const plugins: unknown = (JSON.parse(json) as { plugins?: unknown }).plugins;
  const local = (Array.isArray(plugins) ? plugins : []).filter(
    (p: unknown) => typeof (p as { source?: unknown } | null)?.source === "string",
  ) as { version?: unknown }[];
  if (local.length !== 1) {
    throw new Error(`${MARKETPLACE}: ${local.length} local plugins (string source), expected exactly 1`);
  }
  const version = local[0]?.version;
  if (typeof version !== "string" || !/^\d+\.\d+\.\d+$/u.test(version)) {
    throw new Error(`${MARKETPLACE}: its local plugin has no x.y.z version`);
  }
  return version;
}

/** Why the version must change, or null: skill files changed since the base and the version is the base's. */
export function bumpProblem(changed: readonly string[], base: string, head: string): string | null {
  const skills = changed.filter((f) => f.startsWith("skills/"));
  return skills.length > 0 && base === head
    ? `${MARKETPLACE}: version ${head} is the base's, but ${skills.length} file(s) under skills/ changed (${skills.slice(0, 3).join(", ")}${skills.length > 3 ? ", …" : ""}): bump it`
    : null;
}

function git(root: string, ...args: string[]): string {
  return execFileSync("git", args, { cwd: root, encoding: "utf8" });
}

export function main(argv: readonly string[], root = "."): number {
  const problems = skillProblems(root);
  let head = "";
  try {
    head = pluginVersion(readFileSync(join(root, MARKETPLACE), "utf8"));
  } catch (e) {
    problems.push(String(e instanceof Error ? e.message : e));
  }
  const at = argv.indexOf("--base");
  const base = at >= 0 ? argv[at + 1] : undefined;
  if (base !== undefined && head !== "") {
    const changed = git(root, "diff", "--name-only", `${base}...HEAD`).split("\n").filter(Boolean);
    const before = pluginVersion(git(root, "show", `${base}:${MARKETPLACE}`));
    const bump = bumpProblem(changed, before, head);
    if (bump !== null) {
      problems.push(bump);
    }
  }
  for (const p of problems) {
    process.stderr.write(`${p}\n`);
  }
  return problems.length === 0 ? 0 : 1;
}

if (import.meta.main) {
  process.exit(main(process.argv.slice(2)));
}
