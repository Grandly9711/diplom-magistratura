package kubemutate

import (
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/application/executor"
)

// NewI2PDestinationTLS attaches the captured SAM/TLS stream to the qualified
// Create path. Current authority and the PEP's final recheck are mandatory
// before writing HTTP. Construction opens no connection.
func NewI2PDestinationTLS(captured *kubesession.Captured, authority CreateAuthority) (*Creator, error) {
	if authority == nil {
		return nil, ErrSend
	}
	session := captured.Describe().Session
	origin, dial, err := captured.I2PDestinationClient(session)
	if err != nil {
		return nil, ErrSend
	}
	return &Creator{origin: origin, session: session, profile: executor.TemplateBytesV2,
		authority: authority, dialI2P: dial}, nil
}
