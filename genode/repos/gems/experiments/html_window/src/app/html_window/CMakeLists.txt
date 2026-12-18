cmake_minimum_required(VERSION 3.16)
# The CMake probe lacks the executable-provided Libc::Component::construct.
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
project(html_window LANGUAGES CXX)
find_package(Qt6 REQUIRED COMPONENTS Widgets WebEngineWidgets)
add_executable(html_window main.cpp entry.cc)
target_compile_features(html_window PRIVATE cxx_std_20)
target_link_libraries(html_window PRIVATE Qt6::WebEngineWidgets)
