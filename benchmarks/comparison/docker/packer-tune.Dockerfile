FROM ubuntu:26.04 AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++ cmake make git ca-certificates patch \
 && rm -rf /var/lib/apt/lists/*
ARG APPLY_PATCH=1
WORKDIR /src
COPY packer-tune/packer-v0.0.5.tar.gz packer-tune/tunable.patch /tmp/
RUN tar -xzf /tmp/packer-v0.0.5.tar.gz && if [ "$APPLY_PATCH" = 1 ]; then patch -p1 < /tmp/tunable.patch; fi \
 && cmake -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DPACKER_VERSION_STRING=v0.0.5-tunable \
      -DCMAKE_EXE_LINKER_FLAGS="-static-libstdc++ -static-libgcc" \
 && cmake --build build --target packer

FROM bench-runner:local
COPY --from=build /src/build/packer /usr/local/bin/packer
