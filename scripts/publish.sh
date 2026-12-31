#!/usr/bin/env bash
# Publish the repository to GitHub as a PUBLIC repository.
#
#   GITHUB_TOKEN=<token with repo scope for the owner> GITHUB_OWNER=imiwakjumbo scripts/publish.sh
#
# Environment:
#   GITHUB_TOKEN   (required) token that authenticates as GITHUB_OWNER; never printed or stored
#   GITHUB_OWNER   (default imiwakjumbo) account that owns the repository
#   GITHUB_REPO    (default vectora-health-analytics)
#   PUBLISH_DRY_RUN=1  show what would happen and verify the repository without pushing
#
# The script refuses to publish when the token does not authenticate as GITHUB_OWNER, when the
# working tree is dirty, when gitleaks (if installed) reports a finding, or when the remote
# repository already holds history that is not part of this repository (it never force-pushes).
# It creates the repository only if it does not exist, sets the description and topics, and
# pushes main.
set -euo pipefail

OWNER="${GITHUB_OWNER:-imiwakjumbo}"
REPO="${GITHUB_REPO:-vectora-health-analytics}"
DRY_RUN="${PUBLISH_DRY_RUN:-0}"
: "${GITHUB_TOKEN:?GITHUB_TOKEN must be set (it is never printed or written to disk)}"

cd "$(dirname "$0")/.."
[[ $(git rev-parse --abbrev-ref HEAD) == main ]] || { echo "switch to the main branch first" >&2; exit 1; }
if [[ -n $(git status --porcelain) ]]; then echo "working tree is not clean; commit first" >&2; exit 1; fi
if command -v gitleaks >/dev/null 2>&1; then
  gitleaks detect --source . --redact --no-banner || { echo "secret scan failed; nothing published" >&2; exit 1; }
fi

api() { # api METHOD PATH [JSON body]
  local method="$1" path="$2" body="${3:-}"
  local args=(--silent --show-error --location --request "$method" "https://api.github.com$path")
  # the token is read from the environment by curl's config parser: it never appears in argv or logs
  printf 'header = "Authorization: Bearer %s"\nheader = "Accept: application/vnd.github+json"\nheader = "X-GitHub-Api-Version: 2022-11-28"\nheader = "User-Agent: vectora-publish"\n' "$GITHUB_TOKEN" \
    | curl --config - "${args[@]}" ${body:+--data "$body"} --write-out '\n%{http_code}'
}

login=$(api GET /user | python3 -c 'import json,sys; raw=sys.stdin.read(); body, code = raw.rsplit("\n", 1); print(json.loads(body).get("login", "?") if code == "200" else "?")')
echo "authenticated as: $login"
if [[ "$login" != "$OWNER" ]]; then
  echo "access limitation: this token cannot act for '$OWNER' (it authenticates as '$login')." >&2
  echo "Provide a token for '$OWNER', or run with GITHUB_OWNER=$login if that is where the repository should live." >&2
  exit 2
fi

code=$(api GET "/repos/$OWNER/$REPO" | tail -n 1)
if [[ "$code" == "404" ]]; then
  if [[ "$DRY_RUN" == "1" ]]; then
    echo "dry run: would create public repository $OWNER/$REPO"
    exit 0
  fi
  description="VECTORA: UK public-health analytics. England local-authority indicators (OHID Fingertips), source-aware Wales and Scotland coverage, World Bank context, coverage and missingness, strictly gated forecasting. FastAPI, React, PostgreSQL."
  created=$(api POST /user/repos "{\"name\":\"$REPO\",\"description\":\"$description\",\"private\":false,\"has_issues\":true,\"has_wiki\":false,\"has_projects\":false,\"auto_init\":false}" | tail -n 1)
  [[ "$created" == "201" ]] || { echo "repository creation failed (HTTP $created)" >&2; exit 1; }
  echo "created public repository $OWNER/$REPO"
else
  echo "repository $OWNER/$REPO already exists (HTTP $code): it will not be recreated"
fi
if [[ "$DRY_RUN" == 1 ]]; then echo "dry run: no push performed"; exit 0; fi

remote_url="https://github.com/$OWNER/$REPO.git"
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$remote_url"
else
  git remote add origin "$remote_url"
fi
# The token reaches git through a credential helper that reads the environment: it is never
# embedded in the remote URL, in git's configuration, in the reflog or in the output.
git_auth() {
  git -c "credential.helper=!f() { test \"\$1\" = get && printf 'username=x-access-token\npassword=%s\n' \"\$GITHUB_TOKEN\"; }; f" "$@"
}

# An existing repository is inspected before anything is pushed. The push is never forced and
# is refused when the remote holds any history that is not part of this repository.
mapfile -t remote_refs < <(git_auth ls-remote origin | grep -v '\^{}' || true)
if (( ${#remote_refs[@]} )); then
  for entry in "${remote_refs[@]}"; do
    sha="${entry%%$'\t'*}"
    if ! git merge-base --is-ancestor "$sha" HEAD 2>/dev/null; then
      echo "remote holds history that is not part of this repository (${entry//$'\t'/ }): refusing to push over it" >&2
      exit 3
    fi
  done
  echo "remote: ${#remote_refs[@]} ref(s) inspected, all contained in this repository's history (fast-forward push)"
else
  echo "remote: empty repository; pushing the complete history"
fi

# the topics endpoint takes an object with a `names` array (a bare array is rejected with 422)
topics=$(python3 -c 'import json; print(json.dumps({"names": ["public-health","health-analytics","health-data","uk-health-data","ohid-fingertips","fastapi","react","typescript","postgresql","statistics","forecasting","accessibility","wcag","open-government-licence"]}))')
topics_code=$(api PUT "/repos/$OWNER/$REPO/topics" "$topics" | tail -n 1) || true
if [[ "$topics_code" != 2* ]]; then echo "warning: topics were not set (HTTP $topics_code)" >&2; fi

git_auth push -u origin main
echo "published: $remote_url"
