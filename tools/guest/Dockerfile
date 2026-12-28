# A separate kernel and root filesystem. The emulator runs as nobody.
FROM debian:13-slim AS image
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    python3 sudo fish zsh kmod libbpf1 libzstd1 e2fsprogs cpio gzip linux-image-amd64
COPY . /bench
RUN python3 -IBS /bench/tools/guest/test_check.py -v
RUN python3 -IBS /bench/tools/guest/test_terminal.py -v
RUN install -m 0755 /bench/tools/guest/init.sh /init && \
    useradd --create-home --shell /bin/bash technician && \
    mkdir /image && bash /bench/tools/guest/pack.sh

# Separate test controller. Use the distribution's signed source indexes and
# bundled dependencies. No build tools or custom firmware in the guest OS.
FROM debian:13-slim AS controller
WORKDIR /build
RUN sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/debian.sources && \
    apt-get update -qq && apt-get install -y --no-install-recommends \
    build-essential dpkg-dev libglib2.0-dev libfdt-dev zlib1g-dev pkg-config \
    python3-venv meson ninja-build && apt-get source qemu
COPY tools/guest/controller.py tools/guest/target.h /fixture/
RUN cd qemu-10.0.* && python3 -IBS /fixture/controller.py && \
    ./configure --target-list=x86_64-softmmu --without-default-features --enable-tcg \
    --enable-system --enable-fdt=system --disable-download --disable-install-blobs \
    --disable-werror --disable-debug-info --disable-tools --disable-guest-agent \
    --disable-docs --extra-cflags=-O1 && \
    ninja -C build -j4 qemu-system-x86_64 && cp build/qemu-system-x86_64 /controller

FROM debian:13-slim
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    qemu-system-x86 qemu-utils && rm -rf /var/lib/apt/lists/*
COPY --from=controller /controller /controller
COPY --from=image /image/ /image/
COPY tools/guest/boot.sh /boot.sh
USER nobody
ENTRYPOINT ["/bin/bash","/boot.sh"]
