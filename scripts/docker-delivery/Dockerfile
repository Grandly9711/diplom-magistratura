FROM scratch AS schedule
COPY aprime-v2-delivery-schedule /schedule
USER 65532:65532
ENTRYPOINT ["/schedule"]

FROM schedule AS relay
COPY aprime-pod-trust-state-delivery-relay /worker

FROM schedule AS consumer
COPY aprime-pod-trust-state-delivery-job /worker

FROM scratch AS publisher
COPY aprime-pod-trust-state-job /publisher-job
USER 65532:65532
ENTRYPOINT ["/publisher-job"]

FROM scratch AS feed
COPY aprime-trust-state-serve /feed-server
USER 65532:65532
ENTRYPOINT ["/feed-server"]
