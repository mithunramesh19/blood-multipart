# Keep host binaries out of the build and cache Blood separately from Python.
FROM scratch AS bridge
COPY native/*.blood native/build.sh /

FROM python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS slim

FROM slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends clang-19 lld-19 curl ca-certificates && rm -rf /var/lib/apt/lists/*
ENV PATH="/opt/blood:/usr/lib/llvm-19/bin:${PATH}"
# Pin the Linux x86-64 release and verify its bytes before unpacking the std store.
RUN --mount=type=secret,id=ca,target=/tmp/ca.pem \
    curl --cacert "$(if test -f /tmp/ca.pem; then echo /tmp/ca.pem; else echo /etc/ssl/certs/ca-certificates.crt; fi)" -fLsS --retry 3 https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-linux-x86_64.tar.gz -o /tmp/blood.tar.gz && \
    echo '22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a  /tmp/blood.tar.gz' | sha256sum -c - && \
    mkdir -p /opt/blood && tar xzf /tmp/blood.tar.gz -C /opt/blood && rm /tmp/blood.tar.gz && blood --version
WORKDIR /app
# Compile from the staged sources. Host libraries never enter the build.
RUN --mount=type=bind,source=pkg,target=/app/pkg \
    --mount=type=bind,from=bridge,target=/app/native,rw \
    sh native/build.sh && cp native/libmultipart.so /app/libmultipart.so

FROM slim AS dependencies
COPY framework/requirements.txt /tmp/
RUN --mount=type=secret,id=ca,target=/tmp/ca.pem \
    if test -f /tmp/ca.pem; then export PIP_CERT=/tmp/ca.pem; fi && \
    python -m pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements.txt && \
    python -m pip check

# Test both parser configurations in separate Python processes. Both workers
# run this exact image, with only PARSER and the host port changing.
RUN --mount=type=bind,from=builder,source=/app,target=/compiled \
    --mount=type=bind,source=native,target=/src/native \
    --mount=type=bind,source=framework,target=/src/framework \
    --mount=type=bind,source=parity,target=/app/parity \
    cd /app && mkdir native framework && \
    cp /compiled/libmultipart.so /src/native/*.py native/ && \
    cp /src/framework/app.py /src/framework/protocol.py /src/framework/test_*.py framework/ && \
    python -m unittest native.test_native framework.test_protocol && \
    PARSER=python python -m unittest framework.test_app && \
    PARSER=blood python -m unittest framework.test_app && \
    chmod -R a+rX native framework
WORKDIR /app
USER 65534:65534
CMD ["python", "-m", "uvicorn", "framework.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
