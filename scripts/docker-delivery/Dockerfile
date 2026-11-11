FROM scratch AS schedule
COPY aprime-v2-delivery-schedule /schedule
USER 65532:65532
ENTRYPOINT ["/schedule"]

FROM schedule AS relay
COPY aprime-pod-trust-state-delivery-relay /worker

FROM schedule AS consumer
COPY aprime-pod-trust-state-delivery-job /worker
