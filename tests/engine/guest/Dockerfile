FROM debian:13-slim AS vm
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    python3 python3-pexpect sudo kmod e2fsprogs util-linux smartmontools sg3-utils strace \
    coreutils cpio gzip linux-image-amd64
COPY source/disktest/ /program/source/disktest/
COPY source/disktest_setup/ /program/source/disktest_setup/
COPY source/disktest_entry.py /program/source/
COPY docs/INSTALLATION.md /program/docs/
COPY tests/__init__.py /program/tests/
COPY run.py README.md /program/
COPY tools/direct_archive.py tools/setup_entry.py tools/order_index.py /program/tools/
COPY tests/engine /program/tests/engine
RUN cd /program && python3 -IBS tools/direct_archive.py /delivery && \
    useradd -m -s /bin/bash technician && echo 'technician ALL=(ALL) NOPASSWD: /usr/bin/python3, /usr/bin/strace' >/etc/sudoers.d/bench && \
    install -m 0755 /program/tests/engine/guest/init.sh /init && mkdir /image && bash tests/engine/guest/pack.sh

FROM debian:13-slim
RUN apt-get update -qq && apt-get install -y --no-install-recommends qemu-system-x86
COPY --from=vm /image /image
COPY tests/engine/guest/boot.sh /boot.sh
USER nobody
ENTRYPOINT ["/bin/bash", "/boot.sh"]
