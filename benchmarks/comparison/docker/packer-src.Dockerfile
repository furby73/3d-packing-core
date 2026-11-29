FROM ubuntu:26.04 AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++ cmake make git ca-certificates patch \
 && rm -rf /var/lib/apt/lists/*
ARG PACKER_VERSION_STRING=dev
WORKDIR /src
COPY CMakeLists.txt CMakePresets.json ./
COPY src src
RUN cmake -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DPACKER_VERSION_STRING=$PACKER_VERSION_STRING \
      -DCMAKE_EXE_LINKER_FLAGS="-static-libstdc++ -static-libgcc" \
 && cmake --build build --target packer

FROM bench-runner:local
COPY --from=build /src/build/packer /usr/local/bin/packer
