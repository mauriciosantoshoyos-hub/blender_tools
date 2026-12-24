;; Guix package for Blender Tools.
;; Build:   guix build -f guix.scm
;; Develop: guix shell -D -f guix.scm
(use-modules (guix packages)
             (guix gexp)
             (guix git-download)
             (guix build-system copy)
             ((guix licenses) #:prefix license:)
             (gnu packages python))

(package
  (name "blender-tools")
  (version "1.0.0")
  (source (local-file "." "blender-tools-checkout"
                      #:recursive? #t
                      #:select? (git-predicate (current-source-directory))))
  (build-system copy-build-system)
  (arguments
   (list #:install-plan
         #~'(("blender_tools" "share/blender-tools/extensions/"))))
  (native-inputs (list python))
  (home-page "https://github.com/mauriciosantoshoyos-hub/blender_tools")
  (synopsis "Production tools for Blender, from storyboard to final cut")
  (description
   "Blender Tools adds nineteen tools to Blender for planning, modeling,
rigging, animating, rendering and editing.  They share one file format and one
library, so work moves between them.")
  (license license:gpl3+))
