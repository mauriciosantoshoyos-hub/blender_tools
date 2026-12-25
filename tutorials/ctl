#!/usr/bin/env bash
# Core file: the one entry point for building, running and deploying this app.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
. ./app.conf
PODMAN=${PODMAN:-podman}
IMAGE=localhost/$APP_NAME
VOLUME=$APP_NAME-data
TAGS=-tags=netgo,osusergo,sqlite_omit_load_extension

usage() {
	cat <<-'TXT'
	usage: ./ctl COMMAND
	  doctor                      check that the tools and settings are in place
	  check                       build the UI, then vet and test, with local tools
	  dev                         run with live reload on http://localhost:5173
	  build                       build and test the image from the committed code
	  deploy                      build, back up, switch over, health check, undo on failure
	  rollback                    run the previously deployed version again
	  start | stop | status | logs
	  create-admin USERNAME EMAIL add an admin and print a set-password link
	  backup                      save a copy of the live database in backups/
	  restore FILE                replace the live database with FILE
	TXT
}
die() { echo "error: $*" >&2; exit 1; }
say() { echo "==> $*"; }
need() { command -v "$1" >/dev/null || die "$1 is not installed"; }
deployed() { cat ".deploy/$1" 2>/dev/null || true; }
running() { [ "$($PODMAN inspect -f '{{.State.Running}}' "$APP_NAME" 2>/dev/null)" = true ]; }

core_unchanged() {
	sha256sum --check --quiet core.sha256 ||
		die "core files were edited. Move app code to features/ or web/, or update the skill's core"
}

remove_container() {
	$PODMAN stop -t 10 "$APP_NAME" >/dev/null 2>&1 || true
	$PODMAN rm -f "$APP_NAME" >/dev/null 2>&1 || true
}

# run_version VERSION: replace the container with that version.
run_version() {
	[ -f app.env ] || die "app.env is missing. Copy app.env.example and edit it"
	$PODMAN image inspect "$IMAGE:$1" >/dev/null 2>&1 || die "image $IMAGE:$1 does not exist"
	remove_container
	$PODMAN run -d --name "$APP_NAME" --restart=unless-stopped \
		--read-only --tmpfs /tmp --cap-drop=all --security-opt=no-new-privileges \
		--env-file app.env -v "$VOLUME:/data" -p "127.0.0.1:$PORT:8080" \
		"$IMAGE:$1" >/dev/null
}

# restore_into VERSION NAME: NAME is a backup in the volume, or - for stdin.
restore_into() {
	$PODMAN run --rm -i --read-only --tmpfs /tmp --cap-drop=all --env-file app.env \
		-v "$VOLUME:/data" "$IMAGE:$1" restore "$2"
}

healthy() {
	for _ in $(seq 30); do
		$PODMAN exec "$APP_NAME" /app health >/dev/null 2>&1 && return 0
		sleep 1
	done
	return 1
}

cmd_doctor() {
	local ok=0 t
	for t in git sha256sum "$PODMAN"; do
		if command -v "$t" >/dev/null; then echo "ok       $t"; else echo "MISSING  $t"; ok=1; fi
	done
	for t in go gcc node npm; do
		if command -v "$t" >/dev/null; then echo "ok       $t"; else echo "absent   $t (only 'check' and 'dev' need it)"; fi
	done
	if [ -f app.env ]; then echo "ok       app.env"; else echo "MISSING  app.env (copy app.env.example)"; ok=1; fi
	if command -v "$PODMAN" >/dev/null && ! $PODMAN info >/dev/null 2>&1; then
		echo "BROKEN   $PODMAN info fails. For rootless use, check /etc/subuid and /etc/subgid"; ok=1
	fi
	return $ok
}

cmd_check() {
	need go; need gcc; need npm
	core_unchanged
	say "UI"
	(cd web && npm ci --no-audit --no-fund --silent && npm run build --silent >/dev/null)
	say "Go"
	[ -z "$(gofmt -l .)" ] || die "run gofmt -w on: $(gofmt -l . | tr '\n' ' ')"
	go vet "$TAGS" ./...
	go test "$TAGS" ./...
	say "all checks passed"
}

cmd_dev() {
	need go; need gcc; need npm
	mkdir -p web/build bin
	[ -f web/build/index.html ] || echo '<p>Use the Vite address.</p>' >web/build/index.html
	[ -d web/node_modules ] || (cd web && npm ci --no-audit --no-fund --silent)
	go build "$TAGS" -o bin/dev-app .
	APP_URL=http://localhost:5173 LISTEN=127.0.0.1:8081 DATA_DIR=data SMTP_HOST='' bin/dev-app serve &
	trap 'kill %1 2>/dev/null || true' EXIT
	say "open http://localhost:5173. Restart this command after changing Go code"
	(cd web && API_PORT=8081 npx vite dev --port 5173 --strictPort)
}

version() {
	echo "$(git log -1 --format=%cd --date=format:%Y%m%d)-$(git rev-parse --short=10 HEAD)"
}

cmd_build() {
	need git; need "$PODMAN"
	core_unchanged
	git rev-parse -q --verify HEAD >/dev/null || die "commit first. Images are built from commits"
	[ -z "$(git status --porcelain)" ] || die "commit or stash your changes first. Images are built from commits"
	local v; v=$(version)
	say "building $IMAGE:$v"
	$PODMAN build ${BUILD_ARGS:-} -f Containerfile --build-arg "VERSION=$v" \
		--build-arg "GIT_COMMIT=$(git rev-parse HEAD)" -t "$IMAGE:$v" .
}

cmd_deploy() {
	[ -f app.env ] || die "app.env is missing. Copy app.env.example and edit it"
	cmd_build
	local new old saved=''
	new=$(version); old=$(deployed current)
	if [ -n "$old" ]; then
		running || die "the app is not running, so its data cannot be backed up. Run ./ctl start first"
		saved=$($PODMAN exec "$APP_NAME" /app backup)
		say "database saved as $saved"
	fi
	say "starting $new"
	if ! { run_version "$new" && healthy; }; then
		$PODMAN logs --tail 30 "$APP_NAME" >&2 || true
		remove_container
		[ -n "$old" ] || die "$new did not become healthy. Nothing is running"
		say "$new failed, going back to $old"
		restore_into "$old" "$saved"
		run_version "$old"
		healthy || die "$old did not start either. See ./ctl logs"
		die "$new did not become healthy. $old is running again with its data"
	fi
	mkdir -p .deploy
	if [ "$old" != "$new" ]; then
		[ -z "$old" ] || echo "$old" >.deploy/previous
		echo "$new" >.deploy/current
		echo "$(date -u +%FT%TZ) deploy $new" >>.deploy/history
	fi
	say "$new is live on http://127.0.0.1:$PORT"
}

cmd_rollback() {
	local now back
	now=$(deployed current); back=$(deployed previous)
	[ -n "$back" ] || die "there is no previous version"
	say "switching $now to $back. Data is kept"
	run_version "$back"
	if ! healthy; then
		$PODMAN logs --tail 30 "$APP_NAME" >&2 || true
		run_version "$now"
		die "$back is not healthy with the current data. $now is running again"
	fi
	echo "$back" >.deploy/current
	echo "$now" >.deploy/previous
	echo "$(date -u +%FT%TZ) rollback $back" >>.deploy/history
	say "$back is live"
}

cmd_start() {
	local v; v=$(deployed current)
	[ -n "$v" ] || die "nothing is deployed yet. Run ./ctl deploy"
	run_version "$v"
	healthy || die "not healthy. See ./ctl logs"
	say "$v is running"
}

cmd_status() {
	echo "current   $(deployed current)"
	echo "previous  $(deployed previous)"
	if running; then
		if $PODMAN exec "$APP_NAME" /app health; then echo "state     healthy"; else echo "state     unhealthy"; return 1; fi
	else
		echo "state     stopped"; return 1
	fi
}

cmd_backup() {
	running || die "the app is not running"
	mkdir -p backups
	local f; f=backups/$(date -u +%Y%m%d-%H%M%S).db
	(umask 077; $PODMAN exec "$APP_NAME" /app backup - >"$f.part") || { rm -f "$f.part"; die "backup failed"; }
	mv "$f.part" "$f"
	say "saved $f"
}

cmd_restore() {
	[ $# = 1 ] && [ -f "$1" ] || die "usage: ./ctl restore FILE"
	local v; v=$(deployed current)
	[ -n "$v" ] || die "deploy the app once before restoring into it"
	say "stopping the app and restoring $1. The current data is kept as a backup in the volume"
	remove_container
	if ! restore_into "$v" - <"$1"; then
		cmd_start
		die "restore failed. The data was not changed"
	fi
	cmd_start
}

[ $# -gt 0 ] || { usage; exit 2; }
c=$1; shift
case $c in
doctor | check | dev | build | deploy | rollback | start | status | backup | restore) "cmd_$c" "$@" ;;
stop) remove_container; say "stopped" ;;
logs) exec $PODMAN logs "$@" "$APP_NAME" ;;
create-admin)
	[ $# = 2 ] || die "usage: ./ctl create-admin USERNAME EMAIL"
	if running; then $PODMAN exec "$APP_NAME" /app create-admin "$@"
	elif [ -x bin/dev-app ]; then APP_URL=http://localhost:5173 SMTP_HOST='' bin/dev-app create-admin "$@"
	else die "start the app first with ./ctl deploy or ./ctl dev"; fi ;;
*) usage; exit 2 ;;
esac
