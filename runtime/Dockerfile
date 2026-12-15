ARG BASE
FROM ${BASE} AS system
LABEL org.opencontainers.image.source="https://github.com/dobbyphus/action"
ARG SNAPSHOT
ARG PACKAGES
RUN rm -f /etc/apt/sources.list.d/* \
 && printf 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/%s/ bookworm main\n' "$SNAPSHOT" > /etc/apt/sources.list \
 && printf 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/%s/ bookworm-security main\n' "$SNAPSHOT" >> /etc/apt/sources.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends $PACKAGES \
 && rm -rf /var/lib/apt/lists/*
FROM system AS runtime
WORKDIR /opt/lambdaphus
COPY manifest.json package.json bun.lock build.sh ./
ENV PATH="/opt/lambdaphus/bin:/opt/lambdaphus/node_modules/.bin:$PATH" \
    OH_MY_OPENCODE_FORCE_BASELINE=1 \
    DO_NOT_TRACK=1 \
    OPENCODE_DISABLE_MODELS_FETCH=1
RUN bash build.sh && rm build.sh
USER 10001:10001
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["opencode", "--version"]
