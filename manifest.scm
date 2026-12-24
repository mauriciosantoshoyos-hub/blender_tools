;; Libraries the official Blender download needs, for a container that looks
;; like an ordinary Linux system. See the README for how to use it.
(specifications->manifest
 '("bash" "coreutils" "nss-certs"
   "libx11" "libxi" "libxxf86vm" "libxfixes" "libxrender" "libxkbcommon"
   "libxext" "libxrandr" "libxcursor" "libsm" "libice"
   "mesa" "libglvnd" "vulkan-loader" "wayland" "dbus" "zlib" "gcc-toolchain"))
