package kubemutate

import (
	"net"

	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/application/executor"
)

// NewTorExitTLS binds the v2 Create transport to the sealed SOCKS/HTTPS route.
// Its mandatory authority checks the exact enrolled workload and frozen bytes
// before dialing and again before the write. Construction opens no connection.
func NewTorExitTLS(captured *kubesession.Captured, authority CreateAuthority) (*Creator, error) {
	if authority == nil {
		return nil, ErrSend
	}
	session := captured.Describe().Session
	origin, route, identity, err := captured.TorExitClient(session)
	if err != nil {
		return nil, ErrSend
	}
	identity.NextProtos = []string{"http/1.1"}
	return &Creator{origin: origin, identity: identity, session: session, profile: executor.TemplateBytesV2,
		authority: authority, route: route, dialProxy: (&net.Dialer{}).DialContext}, nil
}
