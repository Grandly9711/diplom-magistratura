// Package releasecrypto authenticates exact DSSE bytes and decodes the bounded
// deploy-only release Statement profile. Key selection is external; envelope
// hints, database labels and signed self-descriptions never supply authority.
package releasecrypto

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/url"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	app "pipeline-tool/internal/aprime/application/releaseauth"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// ErrEncoding rejects an ambiguous or unsupported Statement/configuration frame.
var ErrEncoding = errors.New("release authorization: invalid wire profile")

// Verifier implements the consumer-owned semantic-signature port with Ed25519.
// It returns the payload bytes authenticated by DSSE, without reserialization.
type Verifier struct{}

var _ app.Verifier = Verifier{}

// Verify authenticates frozen bytes using the caller's pinned key, then parses
// the supported Statement profile. Policy/context binding belongs to the service;
// every failure returns zero decoded evidence.
func (Verifier) Verify(ctx context.Context, m app.Material, a app.Authority) (app.Decoded, error) {
	if len(m.Payload) == 0 || len(m.Payload) > app.MaxPayloadBytes || len(m.Envelope) > app.MaxEnvelopeBytes || Digest(m.Payload) != m.PayloadDigest {
		return app.Decoded{}, ErrEncoding
	}
	verified, err := (dsse.Backend{}).Verify(ctx, m.Envelope, sig.Expected{PayloadType: app.PayloadType, Digest: m.PayloadDigest, PublicKey: a.PublicKey})
	if err != nil {
		return app.Decoded{}, err
	}
	if !bytes.Equal(verified.Payload, m.Payload) {
		return app.Decoded{}, ErrEncoding
	}
	// Count signatures only after the accepted DSSE parser verified the frame;
	// payload is taken exclusively from its Verified result, never reparsed here.
	var envelope struct {
		Signatures []json.RawMessage `json:"signatures"`
	}
	if json.Unmarshal(m.Envelope, &envelope) != nil || len(envelope.Signatures) != 1 {
		return app.Decoded{}, ErrEncoding
	}
	claims, err := statement(verified.Payload)
	if err != nil {
		return app.Decoded{}, err
	}
	if err = ctx.Err(); err != nil {
		return app.Decoded{}, err
	}
	return app.Decoded{Claims: claims, Payload: verified.Payload, PayloadDigest: verified.Digest, EnvelopeDigest: Digest(m.Envelope), PublicKeyDigest: verified.PublicKeyDigest}, nil
}

// Digest names exact bytes, independently of any desired-state canonicalization.
func Digest(data []byte) string {
	hash := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(hash[:])
}

var predicateFields = []string{"controlDomainID", "canonicalizationVersion", "principal", "releaseAuthorityKeyID", "authorizationLocator", "sourceRevision", "intentRevision", "configRepository", "specDigest", "clusterIdentity", "namespace", "resourceName", "deploymentName", "container", "clientRequestID", "transportProfile", "notAfter", "action", "expectedDeploymentUID"}
var expectedFields = []string{"controlDomainID", "canonicalizationVersion", "predicateType", "artifactDigest", "specDigest", "clusterIdentity", "namespace", "resourceName", "deploymentName", "container", "clientRequestID", "sourceRevision", "authorizationLocator", "transportProfile", "expectedDeploymentUID", "allowedConfigRepositories", "trustEpoch"}
var authorityFields = []string{"controlDomainID", "keyID", "principal", "purpose", "status", "trustEpoch", "notBefore", "notAfter", "publicKeyDigest"}

// ParseExpected decodes only the flat operator/intake context schema. It does not
// derive an expectation from signed claims, fetch a CR, or calculate specDigest.
func ParseExpected(data []byte) (app.Expected, error) {
	var expected app.Expected
	if err := closed(data, &expected, expectedFields); err != nil {
		return app.Expected{}, err
	}
	if !absoluteURI(expected.PredicateType) {
		return app.Expected{}, ErrEncoding
	}
	return expected, nil
}

// ParseAuthority reads external registry metadata; it cannot contain key bytes.
// Composition attaches a separately pinned PUBLIC KEY PEM. Authenticity/current
// revocation of this policy file remains the operator/provider's responsibility.
func ParseAuthority(data []byte) (app.Authority, error) {
	var authority app.Authority
	if err := closed(data, &authority, authorityFields); err != nil {
		return app.Authority{}, err
	}
	return authority, nil
}

func statement(data []byte) (app.Claims, error) {
	if len(data) > app.MaxPayloadBytes || !dsse.ValidJSONEncoding(data) {
		return app.Claims{}, ErrEncoding
	}
	root, err := object(data, "_type", "subject", "predicateType", "predicate")
	if err != nil {
		return app.Claims{}, err
	}
	if text(root["_type"]) != app.StatementType {
		return app.Claims{}, ErrEncoding
	}
	predicateType := text(root["predicateType"])
	if !absoluteURI(predicateType) {
		return app.Claims{}, ErrEncoding
	}
	decoder := json.NewDecoder(bytes.NewReader(root["subject"]))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('[') || !decoder.More() {
		return app.Claims{}, ErrEncoding
	}
	var raw json.RawMessage
	if decoder.Decode(&raw) != nil || decoder.More() {
		return app.Claims{}, ErrEncoding
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim(']') {
		return app.Claims{}, ErrEncoding
	}
	subject, err := object(raw, "name", "digest")
	if err != nil {
		return app.Claims{}, err
	}
	if name, ok := subject["name"]; ok && text(name) == "" {
		return app.Claims{}, ErrEncoding
	}
	digests, err := object(subject["digest"], "sha256")
	if err != nil || len(digests) != 1 {
		return app.Claims{}, ErrEncoding
	}
	sha := text(digests["sha256"])
	if len(sha) != 64 || strings.Trim(sha, "0123456789abcdef") != "" {
		return app.Claims{}, ErrEncoding
	}
	var claims app.Claims
	if err = closed(root["predicate"], &claims, predicateFields); err != nil {
		return app.Claims{}, err
	}
	fields, err := object(root["predicate"], predicateFields...)
	if err != nil {
		return app.Claims{}, err
	}
	for _, field := range predicateFields {
		if field != "expectedDeploymentUID" {
			if _, ok := fields[field]; !ok {
				return app.Claims{}, ErrEncoding
			}
		}
	}
	if _, ok := fields["expectedDeploymentUID"]; ok && claims.ExpectedDeploymentUID == "" {
		return app.Claims{}, ErrEncoding
	}
	claims.PredicateType = predicateType
	claims.ArtifactDigest = "sha256:" + sha
	return claims, nil
}

func closed(data []byte, dst any, fields []string) error {
	if len(data) == 0 || len(data) > app.MaxPayloadBytes || !dsse.ValidJSONEncoding(data) {
		return ErrEncoding
	}
	values, err := object(data, fields...)
	if err != nil {
		return err
	}
	for key := range values {
		if bytes.Equal(values[key], []byte("null")) {
			return ErrEncoding
		}
		found := false
		for _, field := range fields {
			if key == field {
				found = true
				break
			}
		}
		if !found {
			return ErrEncoding
		}
	}
	if json.Unmarshal(data, dst) != nil {
		return ErrEncoding
	}
	return nil
}

// object accepts standard Statement/ResourceDescriptor extensions but refuses
// duplicate members and aliases for interpreted fields. Predicate/config callers
// additionally close their custom schema and reject null values there.
func object(data []byte, known ...string) (map[string]json.RawMessage, error) {
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return nil, ErrEncoding
	}
	fields := map[string]json.RawMessage{}
	for decoder.More() {
		token, err = decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok || len(fields) >= 64 {
			return nil, ErrEncoding
		}
		if _, duplicate := fields[key]; duplicate {
			return nil, ErrEncoding
		}
		for _, field := range known {
			if field != key && strings.EqualFold(field, key) {
				return nil, ErrEncoding
			}
		}
		var value json.RawMessage
		if decoder.Decode(&value) != nil {
			return nil, ErrEncoding
		}
		fields[key] = value
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		return nil, ErrEncoding
	}
	if _, err = decoder.Token(); err != io.EOF {
		return nil, ErrEncoding
	}
	return fields, nil
}
func text(data []byte) string {
	var value string
	if len(data) == 0 || data[0] != '"' || json.Unmarshal(data, &value) != nil {
		return ""
	}
	return value
}
func absoluteURI(text string) bool {
	u, err := url.Parse(text)
	return err == nil && u.IsAbs() && len(text) <= 1024 && !strings.ContainsAny(text, "\x00\r\n\t ")
}
