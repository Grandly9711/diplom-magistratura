// Package trustcheckpointfile implements the public Linux checkpoint's bounded
// wire codec and durable cross-process store. Root verification belongs to the
// application ports; neither file metadata nor publisher hints confer trust.
package trustcheckpointfile

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"slices"

	"pipeline-tool/internal/aprime/adapters/strictjson"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// Codec uses the typed v1 head encoding for an independently retained restore
// floor. It extracts opaque envelope bytes from the existing publication profile;
// all unsigned transport fields are ignored for trust selection and decisions.
type Codec struct{}

// Digest hashes exact public bytes; it verifies neither authority nor signatures.
func (Codec) Digest(b []byte) string {
	d := sha256.Sum256(b)
	return "sha256:" + hex.EncodeToString(d[:])
}

// HeadDigest normalizes the trusted metadata time to UTC before canonical Go
// struct encoding. Files may contain formatting whitespace, not ambiguous fields.
func (c Codec) HeadDigest(h current.Head) (string, error) {
	h.CheckedAt = h.CheckedAt.UTC()
	b, err := json.Marshal(h)
	if err != nil || len(b) > 65536 {
		return "", current.ErrCurrent
	}
	return c.Digest(b), nil
}

// PublicationEnvelope bounds/strictly decodes the transport only. Authenticated
// KeyState decoding happens later under the external purpose root, never here.
func (Codec) PublicationEnvelope(b []byte) ([]byte, error) {
	var p pub.Publication
	if strictjson.Decode(b, &p, 65536) != nil || len(p.Envelope) == 0 || len(p.Envelope) > 16384 {
		return nil, current.ErrCurrent
	}
	return slices.Clone(p.Envelope), nil
}
