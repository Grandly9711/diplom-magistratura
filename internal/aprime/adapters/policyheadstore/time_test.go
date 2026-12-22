package policyheadstore

import (
	"context"
	"crypto/x509"
	"errors"
	"testing"
	"time"
)

// testClock supplies either a chosen time or a clock error for head-store certificate
// checks. Cases can exercise validity boundaries without depending on wall time.
type testClock struct {
	now time.Time
	err error
}

func (c testClock) Now(context.Context) (time.Time, error) { return c.now, c.err }

// These are time-predicate fixtures; real TLS authentication is separately
// exercised by the two-primary Docker test, not inferred from fabricated chains.
func TestPersistentHeadChannelRequiresCurrentCertificates(t *testing.T) {
	now := time.Date(2026, 11, 9, 12, 0, 0, 0, time.UTC)
	current := func() *x509.Certificate {
		return &x509.Certificate{NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	}
	for _, fault := range []string{"positive", "client-expired", "client-future", "server-leaf-expired", "server-CA-expired", "missing-chain", "nil-cert", "clock-error", "alternate-current-path"} {
		t.Run(fault, func(t *testing.T) {
			s := &Store{clock: testClock{now: now}, client: []*x509.Certificate{current()}, chains: [][]*x509.Certificate{{current(), current()}}}
			want := false
			switch fault {
			case "positive":
				want = true
			case "client-expired":
				s.client[0].NotAfter = now.Add(-time.Nanosecond)
			case "client-future":
				s.client[0].NotBefore = now.Add(time.Nanosecond)
			case "server-leaf-expired":
				s.chains[0][0].NotAfter = now.Add(-time.Nanosecond)
			case "server-CA-expired":
				s.chains[0][1].NotAfter = now.Add(-time.Nanosecond)
			case "missing-chain":
				s.chains = nil
			case "nil-cert":
				s.chains[0][0] = nil
			case "clock-error":
				s.clock = testClock{now: now, err: errors.New("clock unavailable")}
			case "alternate-current-path":
				s.chains[0][1].NotAfter = now.Add(-time.Nanosecond)
				s.chains = append(s.chains, []*x509.Certificate{current(), current()})
				want = true
			}
			if s.currentCertificates(context.Background()) != want {
				t.Fatal("persistent head certificate lifetime check failed:", fault)
			}
		})
	}
}
