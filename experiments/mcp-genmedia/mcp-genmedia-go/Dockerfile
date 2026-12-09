# Use the official Golang image to create a build artifact.
# This stage compiles the Go application.
FROM golang:1.27 AS builder

WORKDIR /app

# Accept build arguments for the server name (e.g. mcp-nanobanana-go, mcp-avtool-go)
# and optional version override (falls back to the repo VERSION file).
ARG SERVER_NAME
ARG VERSION=""
RUN if [ -z "$SERVER_NAME" ]; then echo "SERVER_NAME build arg is required" && exit 1; fi

# Copy the version file and required modules to compile.
COPY VERSION /app/VERSION
COPY mcp-common/ mcp-common/
COPY ${SERVER_NAME}/ ${SERVER_NAME}/

# Build the statically linked binary inside the target module directory,
# injecting the release version so the binary never reports "dev".
WORKDIR /app/${SERVER_NAME}
RUN BUILD_VERSION="${VERSION:-$(tr -d '[:space:]' < /app/VERSION)}" \
    && CGO_ENABLED=0 GOOS=linux GOWORK=off go build -v -trimpath \
         -ldflags "-s -w -X main.version=${BUILD_VERSION}" \
         -o /app/server-bin

# Use a minimal Alpine image for the runtime.
FROM alpine:3.25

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

# Expose standard container port.
EXPOSE 8080

# Run the web service on container startup in HTTP transport mode.
# Configure MCP_AUTH_AUDIENCE (OIDC audience) at deploy time; PORT is read from env.
ENTRYPOINT ["/app/server-bin", "-transport", "http"]
