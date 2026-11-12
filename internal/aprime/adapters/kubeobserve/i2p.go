package kubeobserve

import (
	"time"

	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// NewI2PPodReader seals an Observe credential to the qualified SAM/Destination
// route before collection. Each charged GET uses one authenticated stream.
// A foreign route, TLS identity or credential yields no read capability.
func NewI2PPodReader(endpoint, samAddress, destination string, options securetls.Options, scope obs.Scope, session pod.ObserveSession, caDigest string, selector pod.Selector, clock executor.Clock) (*PodReader, error) {
	if selector == nil || clock == nil || !session.Valid() || !validTarget(scope) ||
		options.LeafSPKIDigest != scope.LeafSPKIDigest || endpoint != "https://"+options.ServerName {
		return nil, ErrRead
	}
	route, err := i2proute.Capture(i2proute.Config{SAMAddress: samAddress, Destination: destination, TLS: options,
		RouteDigest: scope.EndpointDigest, CADigest: caDigest, CredentialDigest: session.CredentialDigest})
	if err != nil {
		return nil, ErrRead
	}
	return &PodReader{base: &Reader{origin: endpoint, scope: scope}, selector: selector, clock: clock,
		clientCurrent: route.ClientCurrent, overlay: &overlayClient{dialer: route, timeout: 30 * time.Second}}, nil
}
