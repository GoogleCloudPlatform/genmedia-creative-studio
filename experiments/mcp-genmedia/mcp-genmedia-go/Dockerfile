# Use the official Golang image on the host build platform so multi-arch builds
# cross-compile natively via GOOS/GOARCH instead of emulating the Go compiler under QEMU.
FROM --platform=$BUILDPLATFORM golang:1.27 AS builder

WORKDIR /app

# Accept build arguments for the server name (e.g. mcp-nanobanana-go, mcp-avtool-go),
# optional version override (falls back to the repo VERSION file), and target platform.
ARG SERVER_NAME
ARG VERSION=""
ARG TARGETOS=linux
ARG TARGETARCH=amd64
RUN if [ -z "$SERVER_NAME" ]; then echo "SERVER_NAME build arg is required" && exit 1; fi

# Copy the version file and required modules to compile.
COPY VERSION /app/VERSION
COPY mcp-common/ mcp-common/
COPY ${SERVER_NAME}/ ${SERVER_NAME}/

# Build the statically linked binary inside the target module directory,
# injecting the release version so the binary never reports "dev".
WORKDIR /app/${SERVER_NAME}
RUN BUILD_VERSION="${VERSION:-$(tr -d '[:space:]' < /app/VERSION)}" \
    && CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} GOWORK=off go build -v -trimpath \
         -ldflags "-s -w -X main.version=${BUILD_VERSION}" \
         -o /app/server-bin

# Shared minimal Alpine runtime stage.
FROM alpine:3.25 AS runtime

ARG SERVER_NAME
RUN apk --no-cache upgrade \
    && apk --no-cache add ca-certificates \
    && if [ "$SERVER_NAME" = "mcp-avtool-go" ]; then \
         echo "Installing ffmpeg for avtool..." && apk --no-cache add ffmpeg; \
       fi \
    && addgroup -S mcp \
    && adduser -S -G mcp -h /app mcp \
    && mkdir -p /app/output \
    && chown -R mcp:mcp /app

WORKDIR /app
COPY --from=builder --chown=mcp:mcp /app/server-bin /app/server-bin

# Confine any local output writes to a dedicated writable directory owned by mcp.
ENV MCP_OUTPUT_ROOT=/app/output

USER mcp:mcp

# Local STDIO OCI target for Official MCP Registry publishing (`docker build --target stdio`).
FROM runtime AS stdio

ARG MCP_SERVER_NAME=""
LABEL org.opencontainers.image.source="https://github.com/GoogleCloudPlatform/genmedia-creative-studio"
LABEL org.opencontainers.image.licenses="Apache-2.0"
LABEL io.modelcontextprotocol.server.name="${MCP_SERVER_NAME}"

# Run in STDIO transport mode (the server binary default).
ENTRYPOINT ["/app/server-bin"]

# Default Cloud Run HTTP stage (final stage so `docker build .` without --target is unchanged).
FROM runtime AS http

# Expose standard container port.
EXPOSE 8080

# Run the web service on container startup in HTTP transport mode.
# Configure MCP_AUTH_AUDIENCE (OIDC audience) at deploy time; PORT is read from env.
ENTRYPOINT ["/app/server-bin", "-transport", "http"]
