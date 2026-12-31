#!/bin/zsh
# The SE-AI case-study stack (M3): a new empty state in /tmp/alm-se-ai, the Authoring API on 58001, the Learner API on
# 58002, the live worker (every agent on Anthropic, examples/se-ai/live_worker.py), the studio (Vite) on 58000, whose
# join links lead to the learner app (Vite) on 58003. Ctrl-C stops them all.
#
#   examples/se-ai/stack.sh [--keep] [--no-worker]
#
# --keep continues with an existing state; --no-worker starts everything but the worker, so no job runs and no model
# is called (a check of the stack). ALM_PYTHON names another Python than the repository's .venv.
#
# Before: Keycloak restarted from compose.identity.yml (it imports dev-assessor and the learner app's client at
# start), the WP3 corpus up, ANTHROPIC_API_KEY in .env, ports 58000-58003 free. The worker calls a paid provider:
# owner-authorized runs only.
set -e
ROOT=${0:A:h:h:h}
PYTHON=${ALM_PYTHON:-$ROOT/.venv/bin/python}
VITE=$ROOT/apps/node_modules/.bin/vite
STATE=${ALM_SE_AI_STATE:-/tmp/alm-se-ai}
KEEP=false WORKER=true
for arg in $@; do
  case $arg in
    --keep) KEEP=true ;;
    --no-worker) WORKER=false ;;
    *) echo "Unknown option $arg: use --keep or --no-worker" >&2; exit 2 ;;
  esac
done

# Every port first, so a port in use stops the start before any state is written.
for port in 58000 58001 58002 58003; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is in use: stop what listens there first (lsof -nP -iTCP:$port -sTCP:LISTEN)" >&2
    exit 2
  fi
done
: ${ALM_OIDC_CLIENT_SECRET:=$(docker inspect py-prototype-alm-keycloak-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^ALM_OIDC_CLIENT_SECRET=//p')}
: ${ALM_OIDC_CLIENT_SECRET:?Set ALM_OIDC_CLIENT_SECRET first}
export ALM_OIDC_CLIENT_SECRET
export LANGFUSE_ENABLED=false CREWAI_DISABLE_TELEMETRY=true CREWAI_TRACING_ENABLED=false

if [[ -e $STATE && $KEEP != true ]]; then
  echo "$STATE exists: pass --keep to continue with it, or remove it for a new run" >&2
  exit 2
fi
mkdir -p $STATE/policies $STATE/exports
[[ -f $STATE/course-template.json ]] || \
  echo '{"format": 1, "creators": ["admin"], "source_scopes": {"wp3": ["wp3"]}}' > $STATE/course-template.json

export ALM_STORE=$STATE/alm.sqlite ALM_POLICY_DIR=$STATE/policies ALM_JOBS_STORE=$STATE/jobs.sqlite \
  ALM_AIMPRO_EXPORTS=$STATE/exports
# Course codes (S12b) are derived from this host secret: drawn once for the state, kept with it, shared by both APIs.
[[ -f $STATE/enrolment-secret ]] || (umask 077; openssl rand -hex 32 > $STATE/enrolment-secret)
export ALM_ENROLMENT_SECRET=$(<$STATE/enrolment-secret)
# Both APIs sign people in through the local realm with the same identity map.
export ALM_OIDC_ISSUER=http://127.0.0.1:58080/realms/alm-dev ALM_IDENTITY_MAP=infra/keycloak/identity-map.dev.json \
  ALM_API_COOKIE_SECURE=false
cd $ROOT
# The APIs and the worker never create the learning store: create it empty here.
[[ -f $ALM_STORE ]] || $PYTHON -c 'import sys; from learning.store import LearningStore; LearningStore(sys.argv[1]).close()' $ALM_STORE
PIDS=()
trap 'kill $PIDS 2>/dev/null' EXIT INT TERM
ALM_COURSE_TEMPLATE=$STATE/course-template.json ALM_OIDC_CLIENT_ID=alm-authoring-api \
ALM_OIDC_REDIRECT_URI=http://127.0.0.1:58000/auth/callback ALM_OIDC_POST_LOGOUT_REDIRECT_URI=http://127.0.0.1:58000/ \
  $PYTHON -m services.authoring_api --port 58001 > $STATE/api.log 2>&1 &
PIDS+=($!)
ALM_OIDC_CLIENT_ID=alm-learner-api \
ALM_OIDC_REDIRECT_URI=http://127.0.0.1:58003/auth/callback ALM_OIDC_POST_LOGOUT_REDIRECT_URI=http://127.0.0.1:58003/ \
  $PYTHON -m services.learner_api --port 58002 > $STATE/learner-api.log 2>&1 &
PIDS+=($!)
if [[ $WORKER == true ]]; then
  $PYTHON examples/se-ai/live_worker.py --poll 1 > $STATE/worker.log 2>&1 &
  PIDS+=($!)
else
  echo "No worker: jobs stay queued and no model is called."
fi
(cd $ROOT/apps/learner && exec $VITE > $STATE/learner-app.log 2>&1) &
PIDS+=($!)
echo "Logs in $STATE: api.log, learner-api.log, worker.log, learner-app.log"
echo "Studio on http://127.0.0.1:58000/studio/, learner app on http://127.0.0.1:58003/learn/"

cd $ROOT/apps/studio && VITE_ALM_LEARNER_APP_URL=http://127.0.0.1:58003/learn $VITE
