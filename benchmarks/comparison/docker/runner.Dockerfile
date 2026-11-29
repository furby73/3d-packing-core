FROM golang:1.24-bookworm AS pack3d
WORKDIR /src
COPY third_party/pack3d /src/third_party/pack3d
COPY pack3d /src/pack3d
WORKDIR /src/pack3d
RUN go mod download && CGO_ENABLED=0 go build -trimpath -o /out/pack3dcli .

FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-numpy \
 && rm -rf /var/lib/apt/lists/*
COPY bin/packer-linux /usr/local/bin/packer
RUN chmod 0755 /usr/local/bin/packer && echo "c33087c76fae952a423e510e3048aa1cacaf8ff459e30e4928bfc4ac3505aba0  /usr/local/bin/packer" | sha256sum -c -
COPY --from=pack3d /out/pack3dcli /usr/local/bin/pack3dcli
COPY harness /opt/harness
