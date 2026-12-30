# Policy generation environment of Experiment 2 (preregistration, section 11).
# Same steps as PickleBall's Dockerfile.generate at 9f69c87, with these differences:
#   - Debian 12 comes from the official image buildpack-deps:bookworm, which already holds
#     curl, gcc, make, wget, unzip, git, python3 and zlib1g-dev (deb.debian.org is blocked).
#     expect, gettext and zip are not installed; nothing in the build or analysis calls them.
#   - Java 19.0.2+7 is the Eclipse Temurin build, not Oracle's. This was not necessary:
#     Oracle's server is reachable. A made-up package gave identical policies with both builds.
#   - Base images are pinned by digest.
# Joern's commit, PickleBall's joern.diff, sbt 1.9.8 and "sbt stage" are unchanged.
FROM eclipse-temurin:19.0.2_7-jdk@sha256:f3fbf1ad599d4b5dbdd7ceb55708d10cb9fafb08e094ef91e92aa63b520a232e AS jdk
FROM buildpack-deps:bookworm@sha256:7b33840603e93b1a5ce7bcca1ea536e8bfcc2c2916f176a361641678fb125e4a
COPY --from=jdk /opt/java/openjdk /data/App/jdk-19.0.2
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    cd /data/App \
    && curl --cacert /run/ca.crt -fsSLO https://github.com/sbt/sbt/releases/download/v1.9.8/sbt-1.9.8.zip \
    && sha256sum sbt-1.9.8.zip && unzip -q sbt-1.9.8.zip && rm sbt-1.9.8.zip && mv sbt/ sbt-1.9.8/
WORKDIR /
COPY joern.diff /root/joern.diff
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    git -c http.sslCAInfo=/run/ca.crt clone -q https://github.com/joernio/joern.git \
    && cd joern \
    && git checkout -q 0e2e8ef6f15f8d3c5423563a31ee6713be5d35dc \
    && git apply /root/joern.diff
WORKDIR /joern/
ENV LANG=en_US.UTF-8 \
    JAVA_HOME=/data/App/jdk-19.0.2 \
    PATH=/data/App/sbt-1.9.8/bin:/data/App/jdk-19.0.2/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
# Maven Central limits this address (HTTP 429), so files come from Google's public mirror of it, through a
# local pass-through (pace.py) that spaces the requests. The build itself is PickleBall's "sbt stage".
RUN --mount=type=secret,id=cacerts,target=/run/cacerts --mount=type=secret,id=javaopts,target=/run/javaopts \
    --mount=type=secret,id=repositories,target=/run/repositories --mount=type=cache,target=/root/.cache/coursier \
    export JAVA_TOOL_OPTIONS="$(cat /run/javaopts) -Dsbt.override.build.repos=true -Dsbt.repository.config=/run/repositories"; \
    sbt stage </dev/null
