// Package truststatedelivery ingests one untrusted public snapshot into the
// actual consumer's authenticated durable adoption. It owns ports, no network,
// credentials, clock or cached validity. No result is an outcome/CI permission.
package truststatedelivery

import (
	"context"
	"errors"
	"regexp"
	"slices"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// ErrDelivery returns no administrative receipt for uncertain transfer/adoption.
var ErrDelivery = errors.New("trust state delivery rejected or unavailable")
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Source returns one complete bounded untrusted publisher transport. It must not
// follow body/redirect authority or return a partial body as completed delivery.
type Source interface {
	Fetch(context.Context) ([]byte, error)
}

// Adopter authenticates the selected purpose's actual root envelope and current
// identity/epoch/revision/status/clock, then confirms independent floor and local
// durability. HTTP or metadata flags cannot replace those checks.
type Adopter interface {
	Adopt(context.Context, string, []byte) (current.Receipt, error)
}

// Service owns one explicit purpose/source and the existing fenced adopter.
// Construction has no I/O and never initializes or repairs missing checkpoint.
type Service struct {
	source  Source
	adopter Adopter
	purpose string
}

// New requires explicit purpose selected outside candidate bytes and concrete
// capabilities; neither source URL nor publisher hints may select it later.
func New(source Source, adopter Adopter, purpose string) (*Service, error) {
	if source == nil || adopter == nil || (purpose != current.Outcome && purpose != current.Witness) {
		return nil, ErrDelivery
	}
	return &Service{source, adopter, purpose}, nil
}

// Fetch performs one complete transfer then actual durable adoption. Failure
// returns zero even if authority/local deny already persisted. No retry, offline
// fallback, active refresh or implicit checkpoint recovery occurs.
func (s *Service) Fetch(ctx context.Context) (current.Receipt, error) {
	if s == nil || ctx.Err() != nil {
		return current.Receipt{}, ErrDelivery
	}
	body, err := s.source.Fetch(ctx)
	if err != nil || ctx.Err() != nil || len(body) == 0 || len(body) > 65536 {
		return current.Receipt{}, ErrDelivery
	}
	receipt, err := s.adopter.Adopt(ctx, s.purpose, slices.Clone(body))
	cursor := receipt.Outcome
	if s.purpose == current.Witness {
		cursor = receipt.Witness
	}
	if err != nil || ctx.Err() != nil || receipt.Floor.Sequence < 1 || !hash.MatchString(receipt.Floor.Digest) || receipt.CheckedAt.IsZero() ||
		(cursor.Status != "revoked" && (s.purpose != current.Witness || cursor.Status != "suspected")) {
		return current.Receipt{}, ErrDelivery
	}
	return receipt, nil
}
