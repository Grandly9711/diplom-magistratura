# Public network/application fixture, no credential or shell/runtime packages.
FROM scratch
COPY ci-probe /ci-probe
USER 10001:10001
ENTRYPOINT ["/ci-probe"]
