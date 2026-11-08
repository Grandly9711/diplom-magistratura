package executor

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// Rejections must occur before opening any configured credentials/DB/transport.
// This tests the driving boundary, not a second copy of PEP decisions.
func TestAmbiguousBootstrapBeforeCapabilities(t *testing.T) {
	control := filepath.Join(t.TempDir(), "bootstrap")
	if err := os.WriteFile(control, []byte(`{"Version":"aprime-executor/v1"}`), 0600); err != nil {
		t.Fatal(err)
	}
	var valid Config
	if err := read(control, &valid, 65536); err != nil || valid.Version != "aprime-executor/v1" {
		t.Fatal("positive decoding control: ", err)
	}
	for _, data := range []string{
		`{"Version":"aprime-executor/v1","Version":"other"}`,
		`{"Version":"aprime-executor/v1","version":"other"}`,
		`{"Version":"aprime-executor/v1","Anchor":null}`,
		`{"Version":"aprime-executor/v1","Anchor":{"KeyID":"a","KeyID":"b"}}`,
		`{"Version":"aprime-executor/v1","Database":{"TLS":{"ServerName":"a","servername":"b"}}}`,
		`{"Version":"aprime-executor/v1","Unknown":"credential"}`,
		"{\"Version\":\"aprime-executor/v1\",\"PolicyFile\":\"\xff\"}",
		`{"Version":"aprime-executor/v1","PolicyFile":"\ud800"}`,
		`{"Version":"aprime-executor/v1"} {}`,
	} {
		t.Run(data, func(t *testing.T) {
			p := filepath.Join(t.TempDir(), "bootstrap")
			if os.WriteFile(p, []byte(data), 0600) != nil {
				t.Fatal("write")
			}
			var cfg Config
			if read(p, &cfg, 65536) == nil {
				t.Fatal("ambiguous bootstrap decoded before capabilities")
			}
			result, err := Run(context.Background(), p, "/not-opened/request")
			if !errors.Is(err, ErrConfiguration) || result.UseCommitted {
				t.Fatalf("ambiguous config reached capabilities: %+v %v", result, err)
			}
		})
	}
}

func TestStrictRetainedRequestShape(t *testing.T) {
	for _, data := range []string{`{"Expected":null}`, `{"Template":"YQ==","template":"Yg=="}`, `{"Expected":{"Command":{"Context":{"Intent":{"Template":"YQ=="}}}}}`, `{"Template":"YQ==\n"}`, `{"Template":"YR=="}`, `{"MarkerVersion":1.5}`} {
		p := filepath.Join(t.TempDir(), "request")
		os.WriteFile(p, []byte(data), 0600)
		var r Request
		if read(p, &r, 3<<20) == nil {
			t.Fatal("ambiguous retained request accepted: " + data)
		}
	}
}
