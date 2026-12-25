;;; Blender 5.3.1 built from source, and Blender Tools for it.
;;;
;;; Guix has Blender 3.6 and libraries to match. Blender 5.3 needs much newer
;;; ones, so the versions it asks for are defined here. They're private to this
;;; file and don't replace anything in your profile.
;;;
;;; Try it:  guix build -L guix blender@5.3.1
(define-module (blender-tools packages)
  #:use-module (guix packages)
  #:use-module (guix gexp)
  #:use-module (guix download)
  #:use-module (guix git-download)
  #:use-module (guix utils)
  #:use-module (guix build-system cmake)
  #:use-module (guix build-system copy)
  #:use-module (guix build-system gnu)
  #:use-module ((guix licenses) #:prefix license:)
  #:use-module (gnu packages)
  #:use-module (srfi srfi-1))

(define pkg specification->package)
(define (lib name) (list (pkg name) "lib"))

;; Blender needs GCC 14 or newer. Its C++ libraries are built with the same one.
(define with-gcc-14
  (let ((toolchain (delay `(("toolchain" ,(pkg "gcc-toolchain@14"))))))
    (lambda (package) (package-with-c-toolchain package (force toolchain)))))

(define (github repository commit hash name version)
  "Return the source of a project on GitHub.  COMMIT is the tag, and HASH the
checksum of its files."
  (origin
    (method git-fetch)
    (uri (git-reference
          (url (string-append "https://github.com/" repository))
          (commit commit)))
    (file-name (git-file-name name version))
    (sha256 (base32 hash))))

(define* (cmake-library name version repository commit hash license
                        #:key (flags #~'()) (inputs '()) (propagated '())
                        (native '()))
  "Return a private library built with CMake, without its tests.  FLAGS are its
CMake settings.  PROPAGATED are the libraries its headers use."
  (with-gcc-14
   (package
     (name name)
     (version version)
     (source (github repository commit hash name version))
     (build-system cmake-build-system)
     (arguments
      (list #:tests? #f
            #:build-type "Release"
            #:configure-flags #~(cons "-DBUILD_SHARED_LIBS=ON" #$flags)))
     (inputs inputs)
     (propagated-inputs propagated)
     (native-inputs native)
     (home-page (string-append "https://github.com/" repository))
     (synopsis (string-append name ", in the version Blender 5.3 needs"))
     (description (string-append "This is " name " in the version that
Blender 5.3 is made for."))
     (license license)
     (properties '((hidden? . #t))))))

(define fmt-12
  (cmake-library
   "fmt" "12.1.0" "fmtlib/fmt" "12.1.0"
   "17b1iwmmpd9cb1g3lzn5pjky73i3268kldmdqpjv6s8rzl73aqk6" license:expat
   #:flags #~'("-DFMT_TEST=OFF" "-DFMT_DOC=OFF")))

(define robin-map-1.4
  (cmake-library
   "robin-map" "1.4.0" "Tessil/robin-map" "v1.4.0"
   "1h56b58d9jiqk1i47qw4cj9cnz9sij9j7nxg62m3pld2mn532j0y" license:expat))

(define tbb-2022
  (cmake-library
   "onetbb" "2022.3.0" "uxlfoundation/oneTBB" "v2022.3.0"
   "0ibwr5cw0zw5dfcdhavr5zbmwqqf7vnsai0gh4mqw475l7lcb08w" license:asl2.0
   #:flags #~'("-DTBB_TEST=OFF" "-DTBB_STRICT=OFF")))

(define imath-3.2
  (cmake-library
   "imath" "3.2.2" "AcademySoftwareFoundation/Imath" "v3.2.2"
   "0djb7awx6y8zqwyf92iz2h1h5ad8fm7xf4k89yi2xr988gd8gcdq" license:bsd-3
   #:flags #~'("-DBUILD_TESTING=OFF")))

(define openjph-0.25
  (cmake-library
   "openjph" "0.25.2" "aous72/OpenJPH" "0.25.2"
   "02hkcn863q15d1y3yzhhqp7xahy70bprn5wflz9yb4x9pd46ls8q" license:bsd-2
   #:flags #~'("-DOJPH_BUILD_EXECUTABLES=OFF" "-DOJPH_BUILD_TESTS=OFF")))

(define openexr-3.4
  (cmake-library
   "openexr" "3.4.10" "AcademySoftwareFoundation/openexr" "v3.4.10"
   "0yapyi7jmcd8p40w9lizswqcxhlg7y261p6qy38s906szgwahy4d" license:bsd-3
   #:flags #~'("-DBUILD_TESTING=OFF" "-DOPENEXR_BUILD_TOOLS=OFF"
               "-DOPENEXR_INSTALL_TOOLS=OFF" "-DOPENEXR_BUILD_EXAMPLES=OFF")
   #:native (list (pkg "pkg-config"))
   #:propagated (list imath-3.2 openjph-0.25 (pkg "libdeflate"))))

(define pystring-1.1
  (cmake-library
   "pystring" "1.1.4" "imageworks/pystring" "v1.1.4"
   "0h12x24skrlx4fv0k5vl8wnar8gi6bq091yp93awkwsbnm8qwkzd" license:bsd-3))

(define minizip-ng-4
  (cmake-library
   "minizip-ng" "4.2.2" "zlib-ng/minizip-ng" "4.2.2"
   "0808mz3692vwd3q5hq64ybbj6q63g9xs326pljnqzw5bavscgw68" license:zlib
   #:flags #~'("-DMZ_BZIP2=OFF" "-DMZ_LZMA=OFF" "-DMZ_ZSTD=OFF"
               "-DMZ_OPENSSL=OFF" "-DMZ_LIBCOMP=OFF" "-DMZ_FETCH_LIBS=OFF"
               "-DMZ_COMPAT=OFF" "-DMZ_PPMD=OFF" "-DMZ_ICONV=OFF")
   #:propagated (list (pkg "zlib"))))

(define opencolorio-2.5
  (cmake-library
   "opencolorio" "2.5.0" "AcademySoftwareFoundation/OpenColorIO" "v2.5.0"
   "0axrgc3c0v5q7gyxwb1a2az0rv1hw6ms2is45gb9ri54zjgcfqxf" license:bsd-3
   #:flags #~'("-DOCIO_BUILD_APPS=OFF" "-DOCIO_BUILD_TESTS=OFF"
               "-DOCIO_BUILD_GPU_TESTS=OFF" "-DOCIO_BUILD_DOCS=OFF"
               "-DOCIO_BUILD_PYTHON=OFF" "-DOCIO_INSTALL_EXT_PACKAGES=NONE")
   #:inputs (list (pkg "expat") (pkg "yaml-cpp") pystring-1.1 minizip-ng-4)
   #:propagated (list imath-3.2)))

(define openimageio-3.1
  (cmake-library
   "openimageio" "3.1.16.0" "AcademySoftwareFoundation/OpenImageIO" "v3.1.16.0"
   "0r5z4i3y9xvl6nq7drp2lrgbhar83fja6aff4s7hm80kscfqk1za" license:asl2.0
   #:flags #~'("-DOIIO_BUILD_TESTS=OFF" "-DBUILD_TESTING=OFF"
               "-DUSE_PYTHON=OFF" "-DUSE_QT=OFF" "-DUSE_FFMPEG=OFF"
               "-DUSE_OPENCV=OFF" "-DUSE_LIBRAW=OFF" "-DUSE_LIBHEIF=OFF"
               "-DUSE_DCMTK=OFF" "-DUSE_PTEX=OFF" "-DUSE_OPENVDB=OFF"
               "-DUSE_JXL=OFF" "-DUSE_FREETYPE=OFF" "-DUSE_GIF=OFF"
               "-DINSTALL_DOCS=OFF" "-DBUILD_DOCS=OFF" "-DSTOP_ON_WARNING=OFF")
   #:native (list (pkg "pkg-config"))
   #:inputs (list (pkg "libjpeg-turbo") (pkg "libpng") (pkg "libtiff")
                  (pkg "libwebp") (pkg "openjpeg") (pkg "zlib") tbb-2022)
   #:propagated (list imath-3.2 openexr-3.4 opencolorio-2.5 fmt-12
                      robin-map-1.4)))

(define opensubdiv-3.7
  (cmake-library
   "opensubdiv" "3.7.0" "PixarAnimationStudios/OpenSubdiv" "v3_7_0"
   "1hrxhsj0cdvqhmg18fh5342rqvp136rqc8fgkp7w3j2zl94vws69" license:asl2.0
   #:flags #~'("-DNO_EXAMPLES=ON" "-DNO_TUTORIALS=ON" "-DNO_REGRESSION=ON"
               "-DNO_DOC=ON" "-DNO_PTEX=ON" "-DNO_CUDA=ON" "-DNO_OPENCL=ON"
               "-DNO_GLFW=ON" "-DNO_TESTS=ON" "-DNO_GLTESTS=ON" "-DNO_OMP=ON")
   #:inputs (list (pkg "mesa"))
   #:propagated (list tbb-2022)))

(define openvdb-13
  (cmake-library
   "openvdb" "13.0.0" "AcademySoftwareFoundation/openvdb" "v13.0.0"
   "0q9ri8mjfyj0wq39d04pjnc5ijv0x28qc7lsfzcr7wmbz1jxvmzs" license:asl2.0
   #:flags #~'("-DOPENVDB_BUILD_BINARIES=OFF" "-DOPENVDB_CORE_STATIC=OFF"
               "-DOPENVDB_USE_DELAYED_LOADING=OFF"
               "-DUSE_EXPLICIT_INSTANTIATION=OFF" "-DUSE_BLOSC=ON"
               "-DUSE_NANOVDB=ON" "-DOPENVDB_BUILD_NANOVDB=ON"
               "-DNANOVDB_USE_OPENVDB=ON" "-DNANOVDB_BUILD_TOOLS=OFF")
   #:propagated (list tbb-2022 (pkg "c-blosc") (pkg "zlib"))))

(define alembic-1.8
  (cmake-library
   "alembic" "1.8.3" "alembic/alembic" "1.8.3"
   "0glfx3cm7r8zn3cn7j4x4ch1ab6igfis0i2lcy23jc56q87r8yj2" license:bsd-3
   #:flags #~'("-DUSE_TESTS=OFF" "-DUSE_BINARIES=OFF"
               "-DALEMBIC_SHARED_LIBS=ON")
   #:propagated (list imath-3.2)))

(define embree-4.4
  (cmake-library
   "embree" "4.4.1" "RenderKit/embree" "v4.4.1"
   "1hyv68b0q6chflf9p1s64z2qcddv7yrh2f4vjf9nclnpgnkjv4k4" license:asl2.0
   #:flags #~'("-DEMBREE_TUTORIALS=OFF" "-DEMBREE_ISPC_SUPPORT=OFF"
               "-DEMBREE_TASKING_SYSTEM=TBB" "-DEMBREE_MAX_ISA=AVX2"
               "-DEMBREE_RAY_MASK=ON" "-DEMBREE_FILTER_FUNCTION=ON")
   #:propagated (list tbb-2022)))

;; Only the headers.  The loader and the driver come from Guix and your system.
(define vulkan-headers-1.4
  (cmake-library
   "vulkan-headers" "1.4.341" "KhronosGroup/Vulkan-Headers" "v1.4.341"
   "132sf6sb91w35cxbsi97sym7s03ayixicj1m238yhpsd12c79ys7" license:asl2.0))

;; The denoiser needs Intel's own compiler and its trained weights to build, so
;; this is the release its makers publish.  Without it, "Denoise" does nothing.
(define openimagedenoise-2.5
  (package
    (name "openimagedenoise")
    (version "2.5.0")
    (source (origin
              (method url-fetch)
              (uri (string-append
                    "https://github.com/RenderKit/oidn/releases/download/v"
                    version "/oidn-" version ".x86_64.linux.tar.gz"))
              (sha256
               (base32
                "07s9zcrnbq0w6cpd5xvks1bp2bmhbwmq7pdpxlrx933ghmaq6ji5"))))
    (build-system copy-build-system)
    (arguments
     (list #:strip-binaries? #f
           ;; They're only ever loaded by Blender, which has the C++ library
           ;; and TBB in memory already.
           #:validate-runpath? #f
           #:install-plan
           #~'(("include" "include")
               ("lib" "lib"
                #:exclude-regexp ("libtbb" "libsycl" "libumf" "_cuda" "_sycl")))))
    (supported-systems '("x86_64-linux"))
    (home-page "https://www.openimagedenoise.org")
    (synopsis "Remove noise from rendered pictures")
    (description "Open Image Denoise cleans up the grain that path tracing
leaves in pictures.")
    (license license:asl2.0)
    (properties '((hidden? . #t)))))

(define eigen-3.4
  (package
    (inherit (pkg "eigen"))
    (version "3.4.0")
    (source (origin
              (method git-fetch)
              (uri (git-reference
                    (url "https://gitlab.com/libeigen/eigen.git")
                    (commit "3.4.0")))
              (file-name (git-file-name "eigen" "3.4.0"))
              (sha256
               (base32
                "0k1c4qnymwwvm68rv6s0cyk08xbw65ixvwqccsh36c2axcqk3znp"))))
    (arguments (list #:tests? #f))
    (properties '((hidden? . #t)))))

;; Blender's fonts are packed in a way that FreeType only reads with Brotli.
(define freetype/woff2
  (let ((base (pkg "freetype")))
    (package
      (inherit base)
      (inputs (modify-inputs (package-inputs base)
                (append (pkg "brotli"))))
      (properties '((hidden? . #t))))))

(define (wheel path hash)
  "Return a Python package that's already built, from PyPI."
  (origin
    (method url-fetch)
    (uri (string-append "https://files.pythonhosted.org/packages/" path))
    (sha256 (base32 hash))))

;; What Blender's own scripts import.
(define blender-python-modules
  (list
   (wheel "9e/7e/7d306ff7cb143e6d975cfa7eb98a93e73495c4deabb7d1b5ecf09ea0fd69/numpy-2.3.4-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
          "0ly9509absyk6vmcrs5z8jmk6jibmf02g2v8i4bmgf04if8n72pw")
   (wheel "a0/f4/c67b0b3f1b9245e8d266f0f112c500d50e5b4e83cb6f3b71b6528104182a/requests-2.34.2-py3-none-any.whl"
          "1q3qw83lj7q63jdr7jxm6y6miczkq034jmg466mwcfpqfb0n039a")
   (wheel "2a/6c/4df62db7d535c9b55abf7dfc92f86f15234eb82f7f45ce9ffc2be9f70743/urllib3-2.8.1-py3-none-any.whl"
          "0d84gfjkzrfqgkvrinzs1yzk74039di3rr2hbg494jssrwg7mq8j")
   (wheel "6d/39/5eec3296860b94ac20bb8ed807725b88f6adfab3f343df592afd975f5f86/certifi-2026.11.20-py3-none-any.whl"
          "13s83lcwkmgkrvs4ds7fkfnds2adn66298iif23vjrrp4hjxy8kl")
   (wheel "30/a7/caf58945e4b58d65a2e1600a58874c054186ed409c4ea39de423a0862dcb/idna-3.22-py3-none-any.whl"
          "1r48i7kv0gsxfhyq0zm26a4wdd9nrrm5v9xv6hw00w9d6gqim8ri")
   (wheel "21/59/0a22abdaa8c34c1daa886001c3f238e9b09dbaeaa75febf7f8f203520774/charset_normalizer-3.5.3-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl"
          "0dq009l87aj9v0271vsl293simxg8vbdfmlbs9hkajf4p929fsv5")
   (wheel "ed/7b/9b38d63008808d7745531bb43633f2310bcfc19c4693b57743f5461f864b/zstandard-0.26.0-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
          "10ifv7gmrc5858aji2hbbhwaydnk1rsq09izwcqwagfkhc5k190i")))

;; Blender 5.3 only accepts Python 3.13, which Guix doesn't have yet.
(define python-for-blender
  (package
    (name "python-for-blender")
    (version "3.13.13")
    (source (github "python/cpython" "v3.13.13"
                    "1ygrcvcp2p72jznva903z663jkxik3mjw5zx9c68f9sr83gkhh15"
                    name version))
    (build-system gnu-build-system)
    (arguments
     (list
      #:tests? #f
      ;; The ready-made modules find the C++ library in Blender's memory.
      #:validate-runpath? #f
      #:configure-flags
      #~(list "--enable-shared" "--with-system-expat" "--without-ensurepip"
              (string-append "--with-openssl=" #$(this-package-input "openssl"))
              (string-append "LDFLAGS=-Wl,-rpath=" #$output "/lib"))
      #:phases
      #~(modify-phases %standard-phases
          (add-after 'install 'add-modules
            (lambda _
              (let ((packages (string-append #$output
                                             "/lib/python3.13/site-packages")))
                (mkdir-p packages)
                (for-each (lambda (file)
                            (invoke "unzip" "-q" "-o" file "-d" packages))
                          '#$blender-python-modules)))))))
    (native-inputs (map pkg '("pkg-config" "unzip")))
    (inputs (map pkg '("bzip2" "expat" "libffi" "openssl" "readline" "sqlite"
                       "xz" "zlib")))
    (home-page "https://www.python.org")
    (synopsis "Python with the modules Blender's scripts need")
    (description "This is the version of Python that Blender 5.3 is built
around, with the modules its scripts import.")
    (license license:psfl)
    (properties '((hidden? . #t)))))

(define blender-source
  (origin
    (method git-fetch/lfs)              ;its artwork is in large file storage
    (uri (git-reference
          (url "https://projects.blender.org/blender/blender.git")
          (commit "v5.3.1")))
    (file-name (git-file-name "blender" "5.3.1"))
    ;; The same checksum nixpkgs publishes for this release.
    (sha256
     (base32 "14f4d9yix8bzmm8ffvszj820f5iidfxy3b36dj036lbvqd86dcnz"))))

(define-public blender-5.3
  (with-gcc-14
   (package
     (name "blender")
     (version "5.3.1")
     (source blender-source)
     (build-system cmake-build-system)
     (arguments
      (list
       #:tests? #f                      ;they need a separate, very large download
       #:build-type "Release"
       #:configure-flags
       #~(let ((python #$(this-package-input "python-for-blender"))
             ;; Ahead of any older headers that come with Guix's loader.
             (vulkan (string-append "-I" #$(this-package-input "vulkan-headers")
                                    "/include")))
           (list
            "-C" "../source/build_files/cmake/config/blender_lite.cmake"
            "-DWITH_LIBS_PRECOMPILED=OFF" "-DWITH_INSTALL_PORTABLE=OFF"
            "-DWITH_ASSERT_RELEASE=OFF" "-DWITH_DOC_MANPAGE=OFF"
            ;; The window: X11, drawn with Vulkan or OpenGL.
            "-DWITH_GHOST_X11=ON" "-DWITH_GHOST_XDND=ON" "-DWITH_X11_XINPUT=ON"
            "-DWITH_GHOST_WAYLAND=OFF"
            "-DWITH_OPENGL_BACKEND=ON" "-DWITH_VULKAN_BACKEND=ON"
            (string-append "-DCMAKE_C_FLAGS=" vulkan)
            (string-append "-DCMAKE_CXX_FLAGS=" vulkan)
            ;; Python comes from the store as it is.
            "-DWITH_PYTHON_INSTALL=OFF" "-DWITH_PYTHON_INSTALL_NUMPY=OFF"
            "-DPYTHON_VERSION=3.13"
            (string-append "-DPYTHON_ROOT_DIR=" python)
            (string-append "-DPYTHON_INCLUDE_DIR=" python "/include/python3.13")
            (string-append "-DPYTHON_LIBRARY=" python "/lib/libpython3.13.so")
            (string-append "-DPYTHON_LIBPATH=" python "/lib")
            (string-append "-DPYTHON_NUMPY_PATH=" python
                           "/lib/python3.13/site-packages")
            (string-append "-DPYTHON_NUMPY_INCLUDE_DIRS=" python
                           "/lib/python3.13/site-packages/numpy/_core/include")
            ;; Rendering.
            "-DWITH_CYCLES=ON" "-DWITH_EMBREE=ON" "-DWITH_CYCLES_OSL=OFF"
            "-DWITH_CYCLES_PATH_GUIDING=OFF" "-DWITH_CYCLES_DEVICE_CUDA=OFF"
            "-DWITH_CYCLES_DEVICE_OPTIX=OFF" "-DWITH_CYCLES_DEVICE_HIP=OFF"
            "-DWITH_CYCLES_DEVICE_ONEAPI=OFF" "-DWITH_OPENIMAGEDENOISE=ON"
            (string-append "-DOPENIMAGEDENOISE_ROOT_DIR="
                           #$(this-package-input "openimagedenoise"))
            ;; Physics, modeling and movement.
            "-DWITH_BULLET=ON" "-DWITH_MOD_FLUID=ON" "-DWITH_MOD_REMESH=ON"
            "-DWITH_MOD_OCEANSIM=ON" "-DWITH_FFTW3=ON" "-DWITH_QUADRIFLOW=ON"
            "-DWITH_IK_SOLVER=ON" "-DWITH_IK_ITASC=ON" "-DWITH_GMP=ON"
            "-DWITH_OPENSUBDIV=ON" "-DWITH_OPENVDB=ON"
            "-DWITH_OPENVDB_BLOSC=ON" "-DWITH_NANOVDB=ON"
            ;; Files, movies and sound.
            "-DWITH_ALEMBIC=ON" "-DWITH_IO_WAVEFRONT_OBJ=ON" "-DWITH_IO_STL=ON"
            "-DWITH_IO_PLY=ON" "-DWITH_IO_FBX=ON" "-DWITH_PUGIXML=ON"
            "-DWITH_POTRACE=ON" "-DWITH_IMAGE_WEBP=ON"
            "-DWITH_IMAGE_OPENJPEG=ON" "-DWITH_CODEC_FFMPEG=ON"
            "-DWITH_CODEC_SNDFILE=ON" "-DWITH_AUDASPACE=ON" "-DWITH_OPENAL=ON"
            "-DWITH_PULSEAUDIO=ON"))
       #:phases
       #~(modify-phases %standard-phases
           (add-after 'unpack 'use-eigen-3.4
             ;; The release is written for a newer Eigen.
             (lambda _
               (substitute* "intern/dualcon/intern/octree.cpp"
                 (("const int Options = Eigen::ComputeFullU \\| Eigen::ComputeFullV;")
                  "")
                 (("Eigen::JacobiSVD<Eigen::Matrix3f, Options> svd = a.jacobiSvd<Options>\\(\\);")
                  (string-append
                   "Eigen::JacobiSVD<Eigen::Matrix3f> svd = "
                   "a.jacobiSvd(Eigen::ComputeFullU | Eigen::ComputeFullV);")))))
           (add-after 'unpack 'use-any-shaderc
             ;; This call only exists in the newest shaderc.  It raises a limit
             ;; that enormous materials can run into.
             (lambda _
               (substitute* "source/blender/gpu/vulkan/vk_shader_compiler.cc"
                 (("options.SetMaxIdBound\\(0xffffff\\);") ""))))
           (add-after 'unpack 'use-ffmpeg-6
             ;; This name is new in FFmpeg 7.1.  It's only a starting value for
             ;; stereo 3D movies, and "not stereo" serves just as well.
             (lambda _
               (substitute* "source/blender/imbuf/movie/intern/movie_write.cc"
                 (("AV_STEREO3D_UNSPEC") "AV_STEREO3D_2D")))))))
     (native-inputs (map pkg '("pkg-config")))
     (inputs
      (append
       (list alembic-1.8 eigen-3.4 embree-4.4 fmt-12 freetype/woff2 imath-3.2
             opencolorio-2.5 openexr-3.4 openimagedenoise-2.5 openimageio-3.1
             opensubdiv-3.7 openvdb-13 python-for-blender tbb-2022
             vulkan-headers-1.4)
       (map pkg
            '("ffmpeg@6" "fftw" "fftwf" "fribidi" "gmp" "harfbuzz"
              "jemalloc" "libepoxy" "libjpeg-turbo" "libpng" "libsndfile"
              "libtiff" "libwebp" "libx11" "libxcursor" "libxfixes" "libxi"
              "libxinerama" "libxkbcommon" "libxrandr" "libxrender" "libxxf86vm"
              "mesa" "openal" "openjpeg" "potrace" "pugixml" "pulseaudio"
              "shaderc" "vulkan-loader" "zlib"))
       (list (lib "zstd"))))
     (native-search-paths
      (list (search-path-specification
             (variable "BLENDER_SYSTEM_EXTENSIONS")
             (separator #f)             ;a single folder
             (files '("share/blender/extensions")))))
     (supported-systems '("x86_64-linux"))
     (home-page "https://www.blender.org")
     (synopsis "Make 3D models, animation and films")
     (description
      "Blender covers the whole 3D pipeline: modeling, rigging, animation,
simulation, rendering, compositing and video editing.  This build draws with
Vulkan or OpenGL under X11, and renders with EEVEE on the graphics card and with Cycles
on the processor.  It leaves out Cycles on the graphics card, USD, motion
tracking and Wayland.")
     (license license:gpl3+))))

(define-public blender-tools
  (package
    (name "blender-tools")
    (version "1.2.0")
    (source (local-file "../../blender_tools" "blender-tools-source"
                        #:recursive? #t))
    (build-system copy-build-system)
    (arguments
     (list #:install-plan
           #~'(("." "share/blender/extensions/system/blender_tools"
                #:exclude-regexp ("__pycache__")))))
    (home-page "https://github.com/mauriciosantoshoyos-hub/blender_tools")
    (synopsis "Production tools for Blender, from storyboard to final cut")
    (description
     "Blender Tools adds twenty tools to Blender for planning, modeling,
rigging, animating, rendering and editing.  They share one file format and one
library, so work moves between them.  An assistant can use every one of them
too.")
    (license (list license:gpl3+ license:bsd-2))))
