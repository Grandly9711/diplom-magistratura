FROM scratch
COPY aprime-dispatch-proxy /proxy
USER 65532:65532
ENTRYPOINT ["/proxy"]
