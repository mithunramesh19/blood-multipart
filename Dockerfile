FROM python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS builder
RUN apt-get update && apt-get install -y --no-install-recommends clang-19 lld-19 curl ca-certificates && rm -rf /var/lib/apt/lists/*
ENV PATH="/opt/blood:/usr/lib/llvm-19/bin:${PATH}"
# Pin the Linux x86-64 release and verify its bytes before unpacking the std store.
RUN --mount=type=secret,id=ca,target=/tmp/ca.pem \
    curl --cacert "$(if test -f /tmp/ca.pem; then echo /tmp/ca.pem; else echo /etc/ssl/certs/ca-certificates.crt; fi)" -fLsS --retry 3 https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-linux-x86_64.tar.gz -o /tmp/blood.tar.gz && \
    echo '22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a  /tmp/blood.tar.gz' | sha256sum -c - && \
    mkdir -p /opt/blood && tar xzf /tmp/blood.tar.gz -C /opt/blood && rm /tmp/blood.tar.gz && blood --version
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends time && rm -rf /var/lib/apt/lists/*
COPY parity/requirements.txt .
RUN --mount=type=secret,id=ca,target=/tmp/ca.pem \
    if test -f /tmp/ca.pem; then export PIP_CERT=/tmp/ca.pem; fi && \
    pip install --no-cache-dir --require-hashes -r requirements.txt
COPY package.blood *.blood ./
RUN blood test && blood build --release -o blood-multipart

# Ship only the compiler output, Python reference and measurement tools.
FROM python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
WORKDIR /app
COPY --from=builder /usr/bin/time /usr/bin/time
COPY --from=builder /usr/local/lib/python3.13/site-packages/python_multipart /usr/local/lib/python3.13/site-packages/python_multipart
COPY --from=builder --chmod=755 /app/blood-multipart ./
COPY parity parity
COPY results results
COPY index.html bench.py server.py test_server.py pyworker.py test_workers.py loadtest.py test_load.py ./
# Cache Python imports before dropping privileges so Python need not compile
# its standard library in every worker and retain that temporary memory.
RUN python -c "import python_multipart" && chmod -R a+rX /app
USER 65534:65534
CMD ["sh", "-ec", "python -m unittest discover -s parity && python -m unittest test_server test_workers test_load && python parity/check.py ./blood-multipart && python bench.py"]
