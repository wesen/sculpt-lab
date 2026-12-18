QT6_COMPONENT_LIB_SO :=
REQUIRES = x86_64
CMAKE_LISTS_DIR = $(PRG_DIR)
CMAKE_TARGET_BINARIES = html_window

QT6_PORT_LIBS = libQt6Core libQt6Gui libQt6Network libQt6OpenGL libQt6PrintSupport libQt6Widgets \
                libQt6Qml libQt6QmlMeta libQt6QmlModels libQt6QmlWorkerScript libQt6Quick libQt6QuickWidgets \
                libQt6WebChannel libQt6WebEngineCore libQt6WebEngineWidgets
LIBS = qt6_cmake egl-minimal libc libm mesa-minimal qt6_component stdcxx nss3 libcrypto-minimal
QT6_GENODE_LIBS_APP += ld.lib.so libcrypto-minimal.lib.so nss3.lib.so
cmake_prepared.tag: $(addprefix build_dependencies/lib/,$(QT6_GENODE_LIBS_APP))
