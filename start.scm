#!/usr/bin/env -S guile --no-auto-compile -s
!#
;;; start.scm: get Blender 5.3 with Blender Tools on Guix, and open it.
;;;
;;;   ./start.scm             pull, install or update, and open Blender
;;;   ./start.scm film.blend  the same, opening a file
;;;
;;; 1. Finds the blender_tools checkout: the one this script sits in, else
;;;    ~/src/blender_tools, which is cloned when it's missing.
;;; 2. Pulls the latest main.
;;; 3. Installs both packages into your profile with `guix install`.
;;; 4. Turns the add-on on, once, and opens Blender.

(use-modules (srfi srfi-1))

(define repo-url "https://github.com/mauriciosantoshoyos-hub/blender_tools.git")

(define (say . parts)
  "Print one progress line made of PARTS (strings)."
  (display (string-append "start.scm: " (apply string-append parts) "\n"))
  (force-output))

(define (run . command)
  "Run COMMAND (a list of strings) and stop with a message when it fails."
  (unless (zero? (status:exit-val (apply system* command)))
    (say "this step failed: " (string-join command " "))
    (exit 1)))

(define (checkout script home)
  "Return the folder of the repository, given the path of this SCRIPT and HOME."
  (let ((here (dirname (canonicalize-path script))))
    (if (file-exists? (string-append here "/guix/blender-tools/packages.scm"))
        here
        (string-append home "/src/blender_tools"))))

;; Python that ticks the add-on, unless it already is.
(define turn-on "import addon_utils, bpy
name = 'bl_ext.system.blender_tools'
if not addon_utils.check(name)[0]:
    bpy.ops.preferences.addon_enable(module=name)
    bpy.ops.wm.save_userpref()")

(define (main arguments)
  "Install and open Blender. ARGUMENTS are this script, then files to open."
  (let* ((home (getenv "HOME"))
         (repo (checkout (first arguments) home))
         (blender (string-append home "/.guix-profile/bin/blender")))
    (if (file-exists? repo)
        (begin (say "getting the latest version")
               (run "git" "-C" repo "pull" "--ff-only"))
        (run "git" "clone" repo-url repo))
    (say "installing Blender 5.3 and Blender Tools")
    (run "guix" "install" "-L" (string-append repo "/guix")
         "blender5.3" "blender-tools")
    (run blender "--background" "--python-expr" turn-on)
    (say "opening Blender")
    (apply execl blender "blender" (cdr arguments))))

(main (command-line))
