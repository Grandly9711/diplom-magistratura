package truststatehttp

import (
	"crypto/tls"
	"crypto/x509"
	"testing"
	"time"
)

// Alternate verified paths can expire independently. This predicate matrix is
// separate from the real loopback leaf/CA/channel tests in conformance.
func TestAuthenticatedChainCurrentRequiresOneCompleteVerifiedPath(t *testing.T) {
	now := time.Unix(100, 0).UTC()
	valid := &x509.Certificate{NotBefore: now.Add(-time.Second), NotAfter: now.Add(time.Second)}
	expired := &x509.Certificate{NotBefore: now.Add(-2 * time.Second), NotAfter: now.Add(-time.Second)}
	future := &x509.Certificate{NotBefore: now.Add(time.Second), NotAfter: now.Add(2 * time.Second)}
	for _, test := range []struct {
		name   string
		chains [][]*x509.Certificate
		want   bool
	}{
		{"no verified chain", nil, false}, {"empty verified chain", [][]*x509.Certificate{{}}, false},
		{"expired leaf", [][]*x509.Certificate{{expired, valid}}, false},
		{"expired CA", [][]*x509.Certificate{{valid, expired}}, false},
		{"not yet valid CA", [][]*x509.Certificate{{valid, future}}, false},
		{"missing CA", [][]*x509.Certificate{{valid, nil}}, false},
		{"complete current chain", [][]*x509.Certificate{{valid, valid}}, true},
		{"alternative current path", [][]*x509.Certificate{{valid, expired}, {valid, valid}}, true},
		{"inclusive x509 endpoints", [][]*x509.Certificate{{{NotBefore: now, NotAfter: now}}}, true},
	} {
		t.Run(test.name, func(t *testing.T) {
			state := &tls.ConnectionState{HandshakeComplete: true, PeerCertificates: []*x509.Certificate{valid}, VerifiedChains: test.chains}
			if got := authenticatedChainCurrent(state, now); got != test.want {
				t.Fatalf("verified-chain time authorization: got%v want%v", got, test.want)
			}
		})
	}
	if authenticatedChainCurrent(nil, now) || authenticatedChainCurrent(&tls.ConnectionState{}, now) {
		t.Fatal("missing authenticated TLS accepted")
	}
}
