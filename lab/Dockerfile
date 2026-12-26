FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /suite
COPY --chown=10001:10001 python_multipart/ python_multipart/
COPY --chown=10001:10001 native/ native/
USER 10001:10001
ENTRYPOINT ["python", "-B", "-m", "native.streams"]
