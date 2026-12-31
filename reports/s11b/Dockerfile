FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
COPY requirements.txt /requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r /requirements.txt
