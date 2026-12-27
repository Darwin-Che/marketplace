# syntax=docker/dockerfile:1
# BuildKit resolves the target architecture even when the Docker daemon is remote.
# Each upstream CPU image already contains the server and its entrypoint.
FROM ghcr.io/huggingface/text-embeddings-inference:cpu-1.10 AS tei-amd64
FROM ghcr.io/huggingface/text-embeddings-inference:cpu-arm64-1.10 AS tei-arm64
FROM tei-${TARGETARCH}
