# A separate kernel and root filesystem. The emulator runs as nobody.
FROM debian:13-slim AS image
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    python3 sudo kmod libbpf1 libzstd1 e2fsprogs cpio gzip linux-image-amd64
COPY . /bench
RUN install -m 0755 /bench/tools/guest/init.sh /init && \
    useradd --create-home --shell /bin/bash technician && \
    mkdir /image && bash /bench/tools/guest/pack.sh

FROM debian:13-slim
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    qemu-system-x86 && rm -rf /var/lib/apt/lists/*
COPY --from=image /image/ /image/
COPY tools/guest/boot.sh /boot.sh
USER nobody
ENTRYPOINT ["/bin/bash","/boot.sh"]
