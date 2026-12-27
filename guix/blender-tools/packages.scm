;;; Blender 5.3.1 and Blender Tools.
;;;
;;;   guix install -L guix blender5.3 blender-tools
;;;
;;; This is the official Blender, as blender.org ships it, so it's complete and
;;; there's nothing to compile.  Guix has no /lib or /usr/lib, so all this does
;;; is tell Blender where the few system libraries it needs are.
(define-module (blender-tools packages)
  #:use-module (guix packages)
  #:use-module (guix gexp)
  #:use-module (guix download)
  #:use-module (guix utils)
  #:use-module (guix build-system copy)
  #:use-module ((guix licenses) #:prefix license:)
  #:use-module (gnu packages base)
  #:use-module (gnu packages bash)
  #:use-module ((gnu packages compression) #:select (zlib))
  #:use-module (gnu packages elf)
  #:use-module (gnu packages freedesktop)
  #:use-module (gnu packages gcc)
  #:use-module (gnu packages gl)
  #:use-module (gnu packages glib)
  #:use-module (gnu packages linux)
  #:use-module (gnu packages pulseaudio)
  #:use-module (gnu packages xdisorg)
  #:use-module (gnu packages xorg))

(define (blender-urls version)
  "Return where the official Linux build of Blender VERSION can be downloaded."
  (map (lambda (server)
         (string-append server "release/Blender" (version-major+minor version)
                        "/blender-" version "-linux-x64.tar.xz"))
       '("https://download.blender.org/"
         "https://mirrors.dotsrc.org/blender/"
         "https://ftp.nluug.nl/pub/graphics/blender/"
         "https://mirrors.ocf.berkeley.edu/blender/")))

(define (system-libraries)
  "Return the libraries Blender expects a Linux system to have.  It brings all
others along itself."
  (list mesa alsa-lib dbus libice libsm libx11 libxcursor libxext
        libxfixes libxi libxinerama libxkbcommon libxrandr libxrender libxt
        libxxf86vm pulseaudio wayland zlib))

;; The script that starts Blender.  Each @NAME@ is filled in below.
(define start-blender "#!@BASH@/bin/bash
export LD_LIBRARY_PATH=\"@LIBRARIES@${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}\"
# The graphics drivers: Vulkan, then OpenGL.
if [ -z \"$VK_ADD_DRIVER_FILES\" ]; then
  export VK_ADD_DRIVER_FILES=\"$(printf '%s:' @MESA@/share/vulkan/icd.d/*.json)\"
fi
export __EGL_VENDOR_LIBRARY_DIRS=\"${__EGL_VENDOR_LIBRARY_DIRS:-@MESA@/share/glvnd/egl_vendor.d}\"
# Add-ons installed with Guix, such as Blender Tools.
if [ -z \"$BLENDER_SYSTEM_EXTENSIONS\" ]; then
  for profile in \"$HOME/.guix-profile\" \"$HOME/.guix-home/profile\" /run/current-system/profile; do
    if [ -d \"$profile/share/blender/extensions\" ]; then
      export BLENDER_SYSTEM_EXTENSIONS=\"$profile/share/blender/extensions\"
      break
    fi
  done
fi
exec @BLENDER@/blender \"$@\"
")

(define-public blender5.3
  (package
    (name "blender5.3")
    (version "5.3.1")
    (source (origin
              (method url-fetch)
              (uri (blender-urls version))
              (sha256 (base32 "1zl2q55q5xh96iac2jam3kcblyma85cc191y4zj5xf2v68jrk51j"))))
    (build-system copy-build-system)
    (arguments
     (list
      #:install-plan #~'(("." "libexec/blender5.3"))
      #:strip-binaries? #f              ;leave the official files as they are
      #:validate-runpath? #f            ;the start script has the libraries
      #:phases
      #~(modify-phases %standard-phases
          (delete 'make-dynamic-linker-cache)
          (add-after 'install 'connect-to-guix
            (lambda _
              (let* ((blender (string-append #$output "/libexec/blender5.3"))
                     (command (string-append #$output "/bin/blender"))
                     (menu (string-append #$output "/share/applications"))
                     (icons (string-append
                             #$output "/share/icons/hicolor/scalable/apps"))
                     (libraries
                      (list #$@(map (lambda (library)
                                      (file-append library "/lib"))
                                    (system-libraries))
                            (string-append #$gcc:lib "/lib")))
                     ;; Mesa either brings OpenGL itself or leaves the front
                     ;; end to libglvnd.  Mixing the two shows a black window.
                     (opengl
                      (if (file-exists?
                           (string-append #$mesa "/lib/libEGL_mesa.so.0"))
                          (list (string-append #$libglvnd "/lib"))
                          '())))
                ;; Blender, and the Python inside it, ask for a loader in
                ;; /lib64, which Guix doesn't have.
                (for-each
                 (lambda (program)
                   (make-file-writable program)
                   (invoke "patchelf" "--set-interpreter"
                           (string-append #$glibc "/lib/ld-linux-x86-64.so.2")
                           program))
                 (cons (string-append blender "/blender")
                       (find-files (string-append blender "/5.3/python/bin")
                                   "^python3\\.[0-9]+$")))
                (mkdir-p (dirname command))
                (copy-file #$(plain-file "start-blender" start-blender) command)
                (chmod command #o755)
                (substitute* command
                  (("@BASH@") #$bash-minimal)
                  (("@LIBRARIES@") (string-join (append opengl libraries) ":"))
                  (("@MESA@") #$mesa)
                  (("@BLENDER@") blender))
                (install-file (string-append blender "/blender.desktop") menu)
                (install-file (string-append blender "/blender.svg") icons)
                (substitute* (string-append menu "/blender.desktop")
                  (("^Exec=blender") (string-append "Exec=" command)))))))))
    (native-inputs (list patchelf))
    (supported-systems '("x86_64-linux"))
    (home-page "https://www.blender.org")
    (synopsis "Make 3D models, animation and films")
    (description
     "Blender covers the whole 3D pipeline: modeling, rigging, animation,
simulation, rendering, compositing and video editing.  This is the official,
complete build from blender.org.")
    (license license:gpl3+)))

;; The folder of this repository.  Guix can't always tell where a file it reads
;; is, so a path relative to this one isn't enough.  This looks the file up the
;; way Guix found it, and makes the answer absolute.
(define repository
  (let ((here (or (search-path %load-path "blender-tools/packages.scm")
                  (current-filename)
                  "guix/blender-tools/packages.scm")))
    (if (file-exists? here)
        (dirname (dirname (dirname (canonicalize-path here))))
        (getcwd))))

(define-public blender-tools
  (package
    (name "blender-tools")
    (version "1.4.0")
    (source (local-file (string-append repository "/blender_tools")
                        "blender-tools-source" #:recursive? #t))
    (build-system copy-build-system)
    (arguments
     (list #:install-plan
           #~'(("." "share/blender/extensions/system/blender_tools"
                #:exclude-regexp ("__pycache__")))))
    (home-page "https://github.com/mauriciosantoshoyos-hub/blender_tools")
    (synopsis "Production tools for Blender, from storyboard to final cut")
    (description
     "Blender Tools adds twenty-one tools to Blender for planning, modeling,
rigging, animating, rendering and editing.  They share one file format and one
library, so work moves between them.  An assistant can use every one of them
too.")
    (license (list license:gpl3+ license:bsd-2))))
