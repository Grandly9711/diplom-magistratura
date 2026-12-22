package signature

import (
	"context"
	"errors"
	"strings"
	"testing"
)

// portFunc exposes a test function as the signature verification backend. Each case can
// observe the exact envelope and expected trust inputs reaching the adapter boundary.
type portFunc func(context.Context, []byte, Expected) (Verified, error)

func (f portFunc) Verify(ctx context.Context, data []byte, e Expected) (Verified, error) {
	return f(ctx, data, e)
}
func expected() Expected {
	return Expected{PayloadType: "type", Digest: "sha256:" + strings.Repeat("a", 64), PublicKey: make([]byte, 32)}
}
func result(e Expected) Verified {
	return Verified{PayloadType: e.PayloadType, Digest: e.Digest, PublicKeyDigest: "sha256:" + strings.Repeat("b", 64), Payload: []byte("verified")}
}

func TestServiceDetachesInputsAndOutputs(t *testing.T) {
	envelope := []byte("envelope")
	pin := expected()
	var retained []byte
	s, _ := New(portFunc(func(_ context.Context, data []byte, e Expected) (Verified, error) {
		data[0] = 'x'
		e.PublicKey[0] = 9
		value := result(e)
		retained = value.Payload
		return value, nil
	}))
	got, err := s.Verify(context.Background(), envelope, pin)
	if err != nil {
		t.Fatal(err)
	}
	if string(envelope) != "envelope" || pin.PublicKey[0] != 0 {
		t.Fatal("port mutated caller buffers")
	}
	retained[0] = 'x'
	if string(got.Payload) != "verified" {
		t.Fatal("port retained result alias")
	}
}
func TestServiceFailsClosed(t *testing.T) {
	if _, err := New(nil); !errors.Is(err, ErrRequest) {
		t.Fatal(err)
	}
	var zero *Service
	if _, err := zero.Verify(context.Background(), []byte("x"), expected()); !errors.Is(err, ErrRequest) {
		t.Fatal(err)
	}
	calls := 0
	s, _ := New(portFunc(func(_ context.Context, _ []byte, e Expected) (Verified, error) { calls++; return result(e), nil }))
	for _, modify := range []func(*Expected){func(e *Expected) { e.PublicKey = nil }, func(e *Expected) { e.PayloadType = "" }, func(e *Expected) { e.PayloadType = " x" }, func(e *Expected) { e.Digest = "" }} {
		pin := expected()
		modify(&pin)
		if _, err := s.Verify(context.Background(), []byte("x"), pin); !errors.Is(err, ErrRequest) {
			t.Fatal(err)
		}
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := s.Verify(ctx, []byte("x"), expected()); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
	if calls != 0 {
		t.Fatal("invalid input reached port")
	}
	failure := errors.New("backend error")
	s, _ = New(portFunc(func(_ context.Context, _ []byte, e Expected) (Verified, error) { return result(e), failure }))
	got, err := s.Verify(context.Background(), []byte("x"), expected())
	if !errors.Is(err, failure) || got.Payload != nil {
		t.Fatal("error exposed result", err)
	}
	s, _ = New(portFunc(func(_ context.Context, _ []byte, e Expected) (Verified, error) {
		v := result(e)
		v.PayloadType = "other"
		return v, nil
	}))
	if _, err := s.Verify(context.Background(), []byte("x"), expected()); !errors.Is(err, ErrResult) {
		t.Fatal(err)
	}
}
