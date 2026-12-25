# Core file: identical in every app. An image only exists if vet and tests passed.
FROM docker.io/library/node:24-trixie-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM docker.io/library/golang:1.27-trixie AS build
WORKDIR /src
ENV CGO_ENABLED=1 GOMODCACHE=/go/pkg/mod GOCACHE=/root/.cache/go-build GOFLAGS="-trimpath -tags=netgo,osusergo,sqlite_omit_load_extension"
COPY go.mod go.sum ./
RUN --mount=type=cache,target=/go/pkg/mod go mod download
COPY . .
COPY --from=web /src/web/build ./web/build
# VERSION comes from ./ctl; GIT_COMMIT and APP_VERSION from AppManager (and GIT_COMMIT from ./ctl too).
ARG VERSION=dev
ARG GIT_COMMIT=
ARG APP_VERSION=
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    go vet ./... && go test ./...
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    go build -ldflags "-s -w -X main.version=${VERSION} -X main.commit=${GIT_COMMIT} -X main.release=${APP_VERSION} -linkmode external -extldflags -static" -o /out/app . \
 && mkdir -p /out/data

FROM scratch
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=build /out/app /app
COPY --from=build --chown=10001:10001 /out/data /data
USER 10001:10001
# AppManager sets PORT from run.port; ./ctl uses this default.
ENV DATA_DIR=/data PORT=8080
VOLUME /data
EXPOSE 8080
ENTRYPOINT ["/app"]
CMD ["serve"]
