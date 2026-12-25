#!/usr/bin/env -S guile --no-auto-compile -s
!#
;;; start.scm: get the latest Blender tutorials, build it and start it on Guix.
;;;
;;;   ./start.scm          pull, build, and run on http://localhost:5173
;;;   ./start.scm check    pull, then any other ctl command (check, build, deploy...)
;;;
;;; 1. Finds the blender_tools checkout: $BLENDER_TOOLS_DIR, else the
;;;    checkout this script sits in, else ~/src/blender_tools.
;;; 2. Clones it when missing, or pulls the latest main when present.
;;; 3. Runs tutorials/ctl inside `guix shell` with Go, GCC (for SQLite),
;;;    Node and git, so nothing has to be installed first. `ctl dev` builds
;;;    the UI and the Go server and starts both (the first run downloads the
;;;    Go and npm packages, which takes a minute).
;;; A dev admin (admin / password1234) is made while the local database in
;;; tutorials/data/ has no users; lessons need no sign-in.

(use-modules (ice-9 match))

(define repo-url "https://github.com/mauriciosantoshoyos-hub/blender_tools.git")
(define app-dir "tutorials")
;; The tools ctl needs. Without versions Guix picks its newest: Go 1.25+ and
;; Node 22.17+ are required (run `guix pull` once if Guix says they are old).
(define packages '("go" "gcc-toolchain" "node" "git" "coreutils" "bash" "nss-certs" "sed" "grep" "findutils"))
(define dev-password "password1234")

(define (say . parts)
  "Print one progress line made of PARTS (strings)."
  (display (string-append "start.scm: " (apply string-append parts) "\n"))
  (force-output))

(define (die . parts)
  "Print why the script stopped (PARTS are strings) and exit with status 1."
  (apply say parts)
  (exit 1))

(define (on-path? program)
  "Return the full path of PROGRAM when it is on $PATH, else #f."
  (search-path (parse-path (or (getenv "PATH") "")) program))

(define (run . args)
  "Run the command ARGS; return #t when it succeeded."
  (zero? (status:exit-val (apply system* args))))

(define (git-command)
  "Return the command prefix for git, borrowing one from Guix when git isn't installed."
  (if (on-path? "git") '("git") '("guix" "shell" "git" "--" "git")))

(define (inside-checkout)
  "Return the repo root when this script sits in a blender_tools checkout, else #f."
  (let* ((script (canonicalize-path (car (command-line))))
         (root (dirname (dirname script))))
    (and (file-exists? (string-append root "/.git"))
         (file-exists? (string-append root "/" app-dir))
         root)))

(define (checkout-dir)
  "Return where the blender_tools checkout lives or should go."
  (or (getenv "BLENDER_TOOLS_DIR")
      (inside-checkout)
      (string-append (getenv "HOME") "/src/blender_tools")))

(define (update! dir)
  "Clone the repo into DIR, or pull the latest main into it.
A failed pull (offline, or local edits) is not fatal: the current files are used."
  (let ((git (git-command)))
    (if (file-exists? (string-append dir "/.git"))
        (begin
          (say "Getting the latest version in " dir)
          (unless (apply run (append git (list "-C" dir "pull" "--ff-only" "origin" "main")))
            (say "Could not pull (offline, or local changes); using the files already there.")))
        (begin
          (say "Downloading blender_tools into " dir)
          (run "mkdir" "-p" (dirname dir))
          (unless (apply run (append git (list "clone" repo-url dir)))
            (die "Could not download " repo-url ". Check the network and your GitHub access."))))))

(define (ctl-arguments args)
  "Return the ctl command for ARGS, the words given to this script; none means dev."
  (match args (() '("dev")) (_ args)))

(define (main args)
  "Update the checkout, then replace this process with ctl in a Guix shell."
  (unless (on-path? "guix") (die "guix is not on PATH. This script needs Guix."))
  (let* ((dir (checkout-dir))
         (ctl-args (ctl-arguments (cdr args)))
         (command (append '("guix" "shell") packages '("--" "./ctl") ctl-args)))
    (update! dir)
    (chdir (string-append dir "/" app-dir))
    (unless (getenv "ADMIN_PASSWORD") (setenv "ADMIN_PASSWORD" dev-password))
    (when (equal? ctl-args '("dev"))
      (say "Starting Blender, explained on http://localhost:5173 (admin sign-in: admin / "
           (getenv "ADMIN_PASSWORD") ")"))
    ;; exec, so Ctrl+C reaches ctl and the servers directly.
    (apply execlp (car command) command)))

(main (command-line))
