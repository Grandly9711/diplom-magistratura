package dsse

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"strings"
	"testing"

	app "pipeline-tool/internal/aprime/application/signature"
)

// vector records an independently specified DSSE example including its payload, digest,
// public key, pre-authentication encoding, signature and envelope. Each representation
// can be checked separately to locate an encoding or verification discrepancy.
type vector struct {
	Name          string          `json:"name"`
	PayloadType   string          `json:"payload_type"`
	PayloadBase64 string          `json:"payload_base64"`
	PayloadDigest string          `json:"payload_sha256"`
	PublicKeyHex  string          `json:"public_key_hex"`
	PAEHex        string          `json:"pae_hex"`
	SignatureHex  string          `json:"signature_hex"`
	Envelope      json.RawMessage `json:"envelope"`
}

// vectors were signed by OpenSSL, not by this adapter's Sign or PAE code.
func vectors(t *testing.T) []vector {
	t.Helper()
	raw, err := os.ReadFile("testdata/ed25519-v1.json")
	if err != nil {
		t.Fatal(err)
	}
	var v []vector
	if err := json.Unmarshal(raw, &v); err != nil {
		t.Fatal(err)
	}
	return v
}
func decodeHex(t *testing.T, value string) []byte {
	t.Helper()
	v, e := hex.DecodeString(value)
	if e != nil {
		t.Fatal(e)
	}
	return v
}
func expectation(t *testing.T, v vector) app.Expected {
	return app.Expected{PayloadType: v.PayloadType, Digest: v.PayloadDigest, PublicKey: decodeHex(t, v.PublicKeyHex)}
}
func rejected(t *testing.T, envelope []byte, expected app.Expected, want error) {
	t.Helper()
	got, err := (Backend{}).Verify(context.Background(), envelope, expected)
	if !errors.Is(err, want) || got.Payload != nil || got.PayloadType != "" || got.Digest != "" || got.PublicKeyDigest != "" {
		t.Fatalf("failure leaked a usable result: %+v, %v; want %v", got, err, want)
	}
}

func TestIndependentOpenSSLVectors(t *testing.T) {
	for _, v := range vectors(t) {
		t.Run(v.Name, func(t *testing.T) {
			body, err := base64.StdEncoding.DecodeString(v.PayloadBase64)
			if err != nil {
				t.Fatal(err)
			}
			pae, err := PAE(v.PayloadType, body)
			if err != nil || !bytes.Equal(pae, decodeHex(t, v.PAEHex)) {
				t.Fatalf("PAE mismatch: %x %v", pae, err)
			}
			result, err := (Backend{}).Verify(context.Background(), v.Envelope, expectation(t, v))
			if err != nil || !bytes.Equal(result.Payload, body) || result.Digest != v.PayloadDigest || result.PublicKeyDigest != sum(expectation(t, v).PublicKey) {
				t.Fatalf("independent signature did not verify: %+v %v", result, err)
			}
		})
	}
}

func TestDSSEPublishedPAEExample(t *testing.T) {
	got, err := PAE("http://example.com/HelloWorld", []byte("hello world"))
	if err != nil || string(got) != "DSSEv1 29 http://example.com/HelloWorld 11 hello world" {
		t.Fatalf("published PAE mismatch: %q %v", got, err)
	}
}

func TestBase64VariantsAndUnauthenticatedHints(t *testing.T) {
	v := vectors(t)[3]
	body, _ := base64.StdEncoding.DecodeString(v.PayloadBase64)
	signature := decodeHex(t, v.SignatureHex)
	for _, encoding := range []*base64.Encoding{base64.StdEncoding, base64.URLEncoding, base64.RawStdEncoding, base64.RawURLEncoding} {
		envelope, _ := json.Marshal(map[string]any{"payload": encoding.EncodeToString(body), "payloadType": v.PayloadType,
			"signatures": []map[string]any{{"sig": encoding.EncodeToString(signature), "keyid": "attacker-can-change-this"}},
			"valid":      true, "extension": map[string]any{"ignored": "per DSSE"}})
		got, err := (Backend{}).Verify(context.Background(), envelope, expectation(t, v))
		if err != nil || !bytes.Equal(got.Payload, body) {
			t.Fatalf("Base64 variant/hint: %v", err)
		}
	}
	envelope, _ := json.Marshal(map[string]any{"payload": v.PayloadBase64, "payloadType": v.PayloadType,
		"signatures": []map[string]any{{"sig": "AA=="}, {"sig": base64.StdEncoding.EncodeToString(signature)}}})
	if _, err := (Backend{}).Verify(context.Background(), envelope, expectation(t, v)); err != nil {
		t.Fatal("valid signature among other signatures rejected:", err)
	}
}

func TestWrongSignatureCannotBecomeDatabaseValid(t *testing.T) {
	v := vectors(t)[0]
	sig := decodeHex(t, v.SignatureHex)
	sig[0] ^= 1
	envelope, _ := json.Marshal(map[string]any{"payload": v.PayloadBase64, "payloadType": v.PayloadType, "valid": true,
		"signatures": []map[string]any{{"sig": base64.StdEncoding.EncodeToString(sig), "keyid": v.PublicKeyHex}}})
	rejected(t, envelope, expectation(t, v), ErrSignature)
}

func TestExactPayloadAndTypeAreAuthenticated(t *testing.T) {
	v := vectors(t)[0]
	var object map[string]json.RawMessage
	json.Unmarshal(v.Envelope, &object)
	object["payload"] = json.RawMessage(`"` + base64.StdEncoding.EncodeToString([]byte(`{"value":1}`)) + `"`)
	changed, _ := json.Marshal(object)
	rejected(t, changed, expectation(t, v), ErrSignature)
	json.Unmarshal(v.Envelope, &object)
	object["payloadType"] = json.RawMessage(`"application/other"`)
	changed, _ = json.Marshal(object)
	expected := expectation(t, v)
	expected.PayloadType = "application/other"
	rejected(t, changed, expected, ErrSignature)
	wrong := expectation(t, v)
	wrong.Digest = "sha256:" + strings.Repeat("0", 64)
	rejected(t, v.Envelope, wrong, ErrBinding)
	wrong = expectation(t, v)
	wrong.PayloadType = "application/other"
	rejected(t, v.Envelope, wrong, ErrBinding)
	wrong = expectation(t, v)
	wrong.PublicKey = bytes.Repeat([]byte{1}, 32)
	rejected(t, v.Envelope, wrong, ErrSignature)
}

func TestEnvelopeRejectsAmbiguityAndMalformedInput(t *testing.T) {
	v := vectors(t)[0]
	for name, data := range map[string][]byte{
		"duplicate-payload":    []byte(`{"payload":"","payload":"","payloadType":"x","signatures":[]}`),
		"escaped-duplicate":    []byte(`{"payload":"","pay\u006coad":"","payloadType":"x","signatures":[]}`),
		"null-payload":         []byte(`{"payload":null,"payloadType":"x","signatures":[{"sig":""}]}`),
		"wrong-case":           []byte(`{"Payload":"","payloadType":"x","signatures":[{"sig":""}]}`),
		"null-signatures":      []byte(`{"payload":"","payloadType":"x","signatures":null}`),
		"empty-signatures":     []byte(`{"payload":"","payloadType":"x","signatures":[]}`),
		"duplicate-signature":  []byte(`{"payload":"","payloadType":"x","signatures":[{"sig":"","sig":""}]}`),
		"null-hint":            []byte(`{"payload":"","payloadType":"x","signatures":[{"sig":"","keyid":null}]}`),
		"bad-base64":           []byte(`{"payload":"!","payloadType":"x","signatures":[{"sig":""}]}`),
		"newline-base64":       []byte(`{"payload":"YQ==\n","payloadType":"x","signatures":[{"sig":""}]}`),
		"bad-signature-base64": []byte(`{"payload":"","payloadType":"x","signatures":[{"sig":"!"}]}`),
		"lone-high-surrogate":  []byte(`{"payload":"","payloadType":"\ud800","signatures":[{"sig":""}]}`),
		"lone-low-surrogate":   []byte(`{"payload":"","payloadType":"\udc00","signatures":[{"sig":""}]}`),
		"invalid-utf8":         []byte{'{', '"', 'x', '"', ':', '"', 0xff, '"', '}'},
		"trailing-object":      append(append([]byte(nil), v.Envelope...), []byte(" {}")...),
		"oversize":             bytes.Repeat([]byte{' '}, app.MaxEnvelopeBytes+1),
		"not-object":           []byte(`[]`),
	} {
		t.Run(name, func(t *testing.T) { rejected(t, data, expectation(t, v), ErrEnvelope) })
	}
	many := strings.Repeat(`{"sig":""},`, 64) + `{"sig":""}`
	rejected(t, []byte(`{"payload":"","payloadType":"x","signatures":[`+many+`]}`), expectation(t, v), ErrEnvelope)
}

// A duplicate with otherwise valid signatures must fail at parsing, rather than
// accidentally fail later because the fixture has no valid signature.
func TestDuplicateValidEnvelopeRejected(t *testing.T) {
	v := vectors(t)[0]
	duplicate := append([]byte(`{"payload":"`+v.PayloadBase64+`",`), v.Envelope[1:]...)
	rejected(t, duplicate, expectation(t, v), ErrEnvelope)
}

// Each alias accompanies a fully valid envelope, so only parser ambiguity can
// explain refusal. EqualFold includes Go encoding/json's Unicode case folding.
func TestCaseFoldAliasesRejected(t *testing.T) {
	v := vectors(t)[0]
	for alias, canonical := range map[string]string{"Payload": "payload", "PAYLOADTYPE": "payloadType", "ſignatures": "signatures", "ſig": "sig", "Keyid": "keyid"} {
		t.Run(alias, func(t *testing.T) {
			var object map[string]any
			if err := json.Unmarshal(v.Envelope, &object); err != nil {
				t.Fatal(err)
			}
			if canonical == "sig" || canonical == "keyid" {
				entry := object["signatures"].([]any)[0].(map[string]any)
				entry["keyid"] = "hint"
				entry[alias] = "attacker-variant"
			} else {
				object[alias] = "attacker-variant"
			}
			envelope, err := json.Marshal(object)
			if err != nil {
				t.Fatal(err)
			}
			rejected(t, envelope, expectation(t, v), ErrEnvelope)
		})
	}
}

func TestUnicodeScannerAndLimits(t *testing.T) {
	v := vectors(t)[0]
	var object map[string]json.RawMessage
	json.Unmarshal(v.Envelope, &object)
	object["extension"] = json.RawMessage(strings.Repeat("[", 63) + "0" + strings.Repeat("]", 63))
	envelope, _ := json.Marshal(object)
	if _, err := (Backend{}).Verify(context.Background(), envelope, expectation(t, v)); err != nil {
		t.Fatal("depth 64 refused:", err)
	}
	object["extension"] = json.RawMessage(strings.Repeat("[", 64) + "0" + strings.Repeat("]", 64))
	envelope, _ = json.Marshal(object)
	rejected(t, envelope, expectation(t, v), ErrEnvelope)

	for _, text := range []string{`{"x":"\ud83d\ude00"}`, `{"x":"\\ud800"}`, `{"x":"escaped \" quote"}`} {
		if !validUnicode([]byte(text)) {
			t.Fatalf("valid Unicode refused: %s", text)
		}
	}
	if _, err := PAE("", nil); !errors.Is(err, ErrEnvelope) {
		t.Fatal(err)
	}
	if _, err := PAE("x", make([]byte, app.MaxPayloadBytes+1)); !errors.Is(err, ErrEnvelope) {
		t.Fatal(err)
	}
	if _, err := PAE(string([]byte{0xff}), nil); !errors.Is(err, ErrEnvelope) {
		t.Fatal(err)
	}
	rejected(t, vectors(t)[0].Envelope, app.Expected{PublicKey: []byte{1}}, ErrEnvelope)
}

func TestSignerProducesIndependentVector(t *testing.T) {
	seed := decodeHex(t, "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
	key := ed25519.NewKeyFromSeed(seed)
	for _, v := range vectors(t) {
		body, _ := base64.StdEncoding.DecodeString(v.PayloadBase64)
		envelope, err := Sign(context.Background(), v.PayloadType, body, "ignored-hint", key)
		if err != nil {
			t.Fatal(err)
		}
		fields, _ := readObject(envelope)
		var signatures []wireSignature
		json.Unmarshal(fields["signatures"], &signatures)
		sig, _ := base64.StdEncoding.DecodeString(signatures[0].Signature)
		if !bytes.Equal(sig, decodeHex(t, v.SignatureHex)) {
			t.Fatal("Go signer differs from OpenSSL vector")
		}
		if _, err := (Backend{}).Verify(context.Background(), envelope, expectation(t, v)); err != nil {
			t.Fatal(err)
		}
	}
	bad := append(ed25519.PrivateKey(nil), key...)
	bad[63] ^= 1
	if _, err := Sign(context.Background(), "type", nil, "", bad); !errors.Is(err, ErrEnvelope) {
		t.Fatal("invalid key accepted:", err)
	}
	if _, err := Sign(context.Background(), "type", nil, "", nil); !errors.Is(err, ErrEnvelope) {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := Sign(ctx, "type", nil, "", key); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
	if _, err := (Backend{}).Verify(ctx, vectors(t)[0].Envelope, expectation(t, vectors(t)[0])); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
}

// FuzzVerifyNeverPanics checks the unauthenticated envelope parser. No accepted
// result may exceed limits or drift from the externally pinned type/digest.
func FuzzVerifyNeverPanics(f *testing.F) {
	f.Add([]byte(`{"payload":"","payloadType":"x","signatures":[{"sig":""}]}`))
	f.Add([]byte(`{"x":"\ud800"}`))
	f.Add([]byte(`null`))
	expected := app.Expected{PublicKey: make([]byte, 32), PayloadType: "x", Digest: "sha256:" + strings.Repeat("0", 64)}
	f.Fuzz(func(t *testing.T, data []byte) {
		got, err := (Backend{}).Verify(context.Background(), data, expected)
		if err == nil && (len(got.Payload) > app.MaxPayloadBytes || got.PayloadType != expected.PayloadType || got.Digest != expected.Digest) {
			t.Fatal("unchecked result")
		}
	})
}
