;; Build the tools:      guix build -f guix.scm
;; Work on the tools:    guix shell -D -f guix.scm
;; Blender 5.3.1 itself: guix build -L guix blender@5.3.1
(add-to-load-path (string-append (dirname (current-filename)) "/guix"))
(@ (blender-tools packages) blender-tools)
