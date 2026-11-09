package observationstore

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"time"

	"github.com/jackc/pgx/v5"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// PodStore is the distinct 024 byte/charge gateway. It uses the existing safe
// explicit mTLS connection factory but exposes no legacy admission/finalizer.
// Every result requires confirmed primary RC COMMIT; there is no write retry.
type PodStore struct {
	base    *Store
	storeID string
	client  []*x509.Certificate
	chains  [][]*x509.Certificate
}

// ConnectPod captures actual loaded/client and verified/server paths. Runtime
// LOGIN/OID/purpose/scope enrollment remains a separate mandatory SQL authority.
func ConnectPod(ctx context.Context, o Options, storeID string) (*PodStore, error) {
	if storeID == "" || o.TLS == nil || len(o.TLS.Certificates) != 1 {
		return nil, pod.ErrProof
	}
	base, err := Connect(ctx, o)
	if err != nil {
		return nil, pod.ErrProof
	}
	s := &PodStore{base: base, storeID: storeID}
	fail := func() (*PodStore, error) {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = base.Close(c)
		return nil, pod.ErrProof
	}
	channel, ok := base.conn.PgConn().Conn().(interface{ ConnectionState() tls.ConnectionState })
	if !ok {
		return fail()
	}
	s.chains = channel.ConnectionState().VerifiedChains
	for _, der := range o.TLS.Certificates[0].Certificate {
		c, err := x509.ParseCertificate(der)
		if err != nil {
			return fail()
		}
		s.client = append(s.client, c)
	}
	if _, err = base.conn.Exec(ctx, "SELECT set_config('application_name','aprime-pod-observation/v1',false)"); err != nil {
		return fail()
	}
	if _, err = s.Now(ctx); err != nil {
		return fail()
	}
	return s, nil
}

// Close releases the one-shot connection without resuming a claim/contact.
func (s *PodStore) Close(ctx context.Context) error {
	if s == nil || s.base == nil {
		return nil
	}
	return s.base.Close(ctx)
}

// Now returns fresh primary time only after actual enrollment/store pins, COMMIT
// and certificate validity at that observed time. It is not clock-health proof.
func (s *PodStore) Now(ctx context.Context) (time.Time, error) {
	data, err := s.raw(ctx, "SELECT pipeline_api.pod_clock()")
	var v struct {
		StoreID     string
		DatabaseNow time.Time
	}
	if err != nil || json.Unmarshal(data, &v) != nil || v.StoreID != s.storeID || v.DatabaseNow.IsZero() || !s.certificates(v.DatabaseNow) {
		return time.Time{}, pod.ErrProof
	}
	return v.DatabaseNow.UTC(), nil
}

func (s *PodStore) raw(ctx context.Context, statement string, args ...any) ([]byte, error) {
	if s == nil || s.base == nil || s.base.conn == nil || ctx.Err() != nil {
		return nil, pod.ErrProof
	}
	// The scoped gateway locks admitted parents/request/trust even for reads;
	// runtime capability remains read-only where its SQL EXECUTE grants say so.
	tx, err := s.base.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return nil, pod.ErrProof
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(c)
	}()
	var data []byte
	if tx.QueryRow(ctx, statement, args...).Scan(&data) != nil || len(data) == 0 || len(data) > 8<<20 || ctx.Err() != nil {
		return nil, pod.ErrProof
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return nil, pod.ErrProof
	}
	return data, nil
}
func (s *PodStore) queryPod(ctx context.Context, statement string, dst any, args ...any) error {
	if _, err := s.Now(ctx); err != nil {
		return pod.ErrProof
	}
	data, err := s.raw(ctx, statement, args...)
	if err != nil || json.Unmarshal(data, dst) != nil {
		return pod.ErrProof
	}
	if _, err = s.Now(ctx); err != nil {
		return pod.ErrProof
	}
	return nil
}
func normalizePod(c *pod.Context) {
	c.DatabaseNow = c.DatabaseNow.UTC()
	c.Challenge.Identity.IssuedAt = c.Challenge.Identity.IssuedAt.UTC()
	c.Challenge.Identity.ExpiresAt = c.Challenge.Identity.ExpiresAt.UTC()
}

// Claim irreversibly claims one latest issued request; uncertainty grants no read.
func (s *PodStore) Claim(ctx context.Context, id string) (pod.Context, error) {
	var c pod.Context
	if s.queryPod(ctx, "SELECT pipeline_api.claim_pod_observation($1::uuid)", &c, id) != nil {
		return pod.Context{}, pod.ErrProof
	}
	normalizePod(&c)
	return c, nil
}

// Step charges exactly the next ordinal before one external contact.
func (s *PodStore) Step(ctx context.Context, id string, ordinal int64) (pod.Context, error) {
	var c pod.Context
	if s.queryPod(ctx, "SELECT pipeline_api.charge_pod_contact($1::uuid,$2::bigint)", &c, id, ordinal) != nil {
		return pod.Context{}, pod.ErrProof
	}
	normalizePod(&c)
	return c, nil
}

// Load renews current scoped state/time without resetting a claim or counter.
func (s *PodStore) Load(ctx context.Context, id string) (pod.Context, error) {
	var c pod.Context
	if s.queryPod(ctx, "SELECT pipeline_api.load_pod_observation($1::uuid)", &c, id) != nil {
		return pod.Context{}, pod.ErrProof
	}
	normalizePod(&c)
	return c, nil
}

// Submit admits one exact byte pair. Lost COMMIT returns zero receipt even if
// persisted; explicit Controller read is the recovery path, never blind resubmit.
func (s *PodStore) Submit(ctx context.Context, id string, signed pod.Signed) (pod.Receipt, error) {
	vid, err := uuid()
	if err != nil {
		return pod.Receipt{}, pod.ErrProof
	}
	var receipt pod.Receipt
	if s.queryPod(ctx, "SELECT pipeline_api.submit_pod_observation($1::uuid,$2::uuid,$3::bytea,$4::bytea)", &receipt, id, vid, signed.Payload, signed.Envelope) != nil {
		return pod.Receipt{}, pod.ErrProof
	}
	receipt.ReceivedAt = receipt.ReceivedAt.UTC()
	return receipt, nil
}

// Current withholds absent/newer pending rounds; it authenticates no signatures.
func (s *PodStore) Current(ctx context.Context, attempt string) (pod.Stored, error) {
	var stored pod.Stored
	if s.queryPod(ctx, "SELECT pipeline_api.read_current_pod_observation($1::uuid)", &stored, attempt) != nil {
		return pod.Stored{}, pod.ErrProof
	}
	normalizePod(&stored.Context)
	stored.Receipt.ReceivedAt = stored.Receipt.ReceivedAt.UTC()
	return stored, nil
}
func (s *PodStore) certificates(at time.Time) bool {
	valid := func(path []*x509.Certificate) bool {
		if len(path) == 0 {
			return false
		}
		for _, c := range path {
			if c == nil || at.Before(c.NotBefore) || !at.Before(c.NotAfter) {
				return false
			}
		}
		return true
	}
	if s == nil || !valid(s.client) {
		return false
	}
	for _, path := range s.chains {
		if valid(path) {
			return true
		}
	}
	return false
}
