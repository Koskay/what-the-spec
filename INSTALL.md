# Install What the Spec? in an API project

Use this guide when a developer asks to install the skills from Git. Installation places one copy of the package under `.open-docs/tool/` in the **receiving API project**. Each selected agent gets a relative link to each skill. Initialization starts later, when the developer explicitly invokes `wts-init`.

## Choose the destination

Run the recipe from the receiving project's root. Confirm the absolute path with `pwd -P`, especially if the project lives in a monorepo. The recipe needs Bash, Git, standard Unix file utilities and a filesystem that supports directory symlinks.

Set the following environment variables in that shell:

| Variable | Value |
| --- | --- |
| `WTS_REPO_URL` | The Git URL supplied by the developer. |
| `WTS_SKILLS_DIR` | A directory relative to the project root. Use `.agents/skills` for Codex or Gemini CLI, `.claude/skills` for Claude Code, or `.grok/skills` for Grok Build. For another client, use its documented project skills directory. |
| `WTS_REF` (optional) | The requested tag, commit, or remote branch such as `origin/main`. Defaults to the cloned repository's HEAD. |

For example, to register Codex in the current project, set `export WTS_SKILLS_DIR=.agents/skills` and export `WTS_REPO_URL` with the actual URL. To register another client afterwards, repeat the recipe with its directory and the same revision.

## Copy and register the skills

Run the complete block in the same shell. It checks the source package and existing skill names before registering the skills. An identical installation can be reused. A conflicting package or skill produces an error naming the path to inspect.

```bash
bash <<'WTS_INSTALL'
set -eu
: "${WTS_REPO_URL:?Set WTS_REPO_URL to the supplied Git URL}"
: "${WTS_SKILLS_DIR:?Set WTS_SKILLS_DIR to the project skills directory}"

fail() { printf '%s\n' "$*" >&2; exit 1; }
skills=(wts-init wts-describe wts-batch wts-refresh)
registry=$WTS_SKILLS_DIR
package=.open-docs/tool
case "/$registry/" in
  *'//'*|*'/../'*|*'/./'*|/.open-docs/*) fail "Expected a project-relative agent directory: $registry" ;;
esac
for path in "$package" "$registry"; do
  while [[ "$path" != . ]]; do
    [[ ! -L "$path" ]] || fail "Directory is a symlink; check the physical destination: $path"
    [[ ! -e "$path" || -d "$path" ]] || fail "Expected a directory: $path"
    path=$(dirname "$path")
  done
done

scratch=$(mktemp -d)
stage=''
cleanup() {
  rm -rf -- "$scratch"
  if [[ -n "$stage" ]]; then rm -rf -- "$stage"; fi
}
trap cleanup EXIT
git clone --quiet --no-checkout -- "$WTS_REPO_URL" "$scratch/source"
git -C "$scratch/source" checkout --quiet --detach "${WTS_REF:-HEAD}"
revision=$(git -C "$scratch/source" rev-parse HEAD)
for file in tool/build_openapi.py tool/templates/api-reference.html; do
  [[ -s "$scratch/source/$file" ]] || fail "Incomplete source package at $revision: missing $file"
done
for name in "${skills[@]}"; do
  [[ -s "$scratch/source/skills/$name/SKILL.md" ]] || fail "Incomplete source package: $name/SKILL.md"
done

mkdir -p .open-docs
mkdir .open-docs/.wts-install || fail "Install already active or interrupted. Inspect .open-docs/.wts-install before retrying."
stage=.open-docs/.wts-install
cp -R "$scratch/source/tool" "$stage/tool"
cp -R "$scratch/source/skills" "$stage/tool/skills"
if [[ -d "$package" ]]; then
  diff -qr -x __pycache__ "$stage/tool" "$package" || fail "Installed package differs: $package. Review the differences before replacing it."
fi

up=''
path=$registry
while [[ "$path" != . ]]; do up="../$up"; path=$(dirname "$path"); done
for name in "${skills[@]}"; do
  link=$registry/$name
  target=$up$package/skills/$name
  if [[ -e "$link" || -L "$link" ]]; then
    [[ -L "$link" && "$(readlink "$link")" == "$target" ]] || fail "Skill name already in use: $link"
  fi
done

mkdir -p "$registry"
if [[ ! -d "$package" ]]; then
  mv "$stage/tool" "$package"
fi
for name in "${skills[@]}"; do
  link=$registry/$name
  if [[ ! -L "$link" ]]; then ln -s "$up$package/skills/$name" "$link"; fi
  [[ -L "$link" && -s "$link/SKILL.md" ]] || fail "Unusable skill link: $link"
done
printf 'Installed %s in %s at %s\n' "${skills[*]}" "$registry" "$revision"
WTS_INSTALL
```

Report the installed revision, the receiving project path and the skill directory. Finish the installation here. The developer's first command is `wts-init`. Its configuration and the project's cards belong alongside `.open-docs/tool/` and persist when another agent is registered.
