FROM ubuntu:24.04 AS build
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential cmake git ca-certificates curl \
      libcgal-dev libgmp-dev libmpfr-dev libboost-dev libgsl-dev libglm-dev libtbb-dev \
      qtbase5-dev libqt5svg5-dev libgl-dev libgif-dev nlohmann-json3-dev libfmt-dev libgtest-dev \
 && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /usr/local/include/mapbox \
 && curl -fsSL -o /usr/local/include/mapbox/earcut.hpp https://raw.githubusercontent.com/mapbox/earcut.hpp/v2.2.4/include/mapbox/earcut.hpp
COPY third_party/sparrow-3d /opt/src/sparrow-3d
COPY third_party/MeshCore /opt/src/MeshCore
COPY sparrow /opt/src/cli
RUN cmake -S /opt/src/cli -B /opt/build -DCMAKE_BUILD_TYPE=Release \
      -DSPARROW_DIR=/opt/src/sparrow-3d -DMESHCORE_DIR=/opt/src/MeshCore \
 && cmake --build /opt/build --target sparrow_cli -j 8 \
 && strip /opt/build/sparrow_cli

FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgsl27 libtbb12 libtbbmalloc2 libgmp10 libmpfr6 libqt5widgets5t64 libqt5svg5 libqt5gui5t64 libqt5core5t64 libgif7 libfmt9 libgl1 locales \
 && sed -i 's/^# *en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen && locale-gen \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/build/sparrow_cli /usr/local/bin/sparrow_cli
RUN mkdir -p /opt/src/MeshCore/datasets
ENTRYPOINT ["/usr/local/bin/sparrow_cli"]
