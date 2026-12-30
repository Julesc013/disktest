FROM debian:13-slim AS vm
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    python3 python3-pexpect sudo kmod e2fsprogs util-linux smartmontools sg3-utils strace \
    coreutils cpio gzip linux-image-amd64
COPY . /program/
RUN cd /program && python3 -IBS tools/build.py /delivery && \
    useradd -m -s /bin/bash technician && echo 'technician ALL=(ALL) NOPASSWD: /usr/bin/python3, /usr/bin/strace' >/etc/sudoers.d/bench && \
    install -m 0755 /program/tests/guest/init.sh /init && mkdir /image && bash tests/guest/pack.sh

FROM debian:13-slim
RUN apt-get update -qq && apt-get install -y --no-install-recommends qemu-system-x86
COPY --from=vm /image /image
COPY tests/guest/boot.sh /boot.sh
USER nobody
ENTRYPOINT ["/bin/bash", "/boot.sh"]
