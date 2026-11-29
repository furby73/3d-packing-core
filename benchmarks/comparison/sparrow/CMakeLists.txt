cmake_minimum_required(VERSION 3.14 FATAL_ERROR)
project(sparrow_cli CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -pthread -include cstdint")

set(SPARROW_DIR "" CACHE PATH "sparrow-3d source")
set(MESHCORE_DIR "" CACHE PATH "MeshCore source")

set(CGAL_DO_NOT_WARN_ABOUT_CMAKE_BUILD_TYPE "TRUE")
find_package(CGAL REQUIRED)
link_libraries(CGAL::CGAL)
find_package(fmt REQUIRED)
link_libraries(fmt::fmt)

add_compile_definitions(GLM_ENABLE_EXPERIMENTAL)
set(MESHCORE_BUILD_DEMOS OFF CACHE BOOL "" FORCE)
add_subdirectory(${MESHCORE_DIR} meshcore)

file(GLOB SPARROW_SOURCES ${SPARROW_DIR}/src/*.cpp)
add_executable(sparrow_cli sparrow_cli.cpp ${SPARROW_SOURCES})
target_include_directories(sparrow_cli PRIVATE ${SPARROW_DIR}/include)
target_compile_definitions(sparrow_cli PRIVATE SOLUTION_DIR="/tmp/")
target_link_libraries(sparrow_cli PUBLIC MeshCore)
